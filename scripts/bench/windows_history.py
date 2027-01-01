"""Run in a fresh process per history size. Only a new synthetic case under TEMP is used."""
import gc
import hashlib
import json
import os
import re
import shutil
import statistics
import sys
import tempfile
import time
from pathlib import Path

import psutil


def main(root, n):
    os.environ.update(DFC_DATA_DIR=str(root / "data"), DFC_DATASETS_DIR=str(root / "empty"))
    from dfc import api, db, disk, jobs
    from windows_files import OFF, digest

    image = root / "case.img"
    # Construct the fixture outside the process whose peak working set we measure.
    import subprocess
    subprocess.run([sys.executable, "-c",
                    "from pathlib import Path; import sys; from windows_files import make; make(Path(sys.argv[1]), 1000)",
                    str(image)], cwd=Path(__file__).resolve().parent, check=True)
    sha = digest(image)
    c = db.conn()
    with c:
        c.execute("INSERT INTO cases(id,name,kind,created) VALUES(1,'Synthetic','training',1)")
        c.execute("INSERT INTO evidence(id,case_id,label,path,kind,sha256,size,verify_ok) VALUES(1,1,'practice',?,'raw',?,?,1)",
                  (str(image), sha, image.stat().st_size))
        c.execute("INSERT INTO notes(case_id,ts,body) VALUES(1,1,'Synthetic <note>')")
        for i in range(n):
            kind = ("artifacts", "recover_deleted", "hash_evidence", "partition_scan")[i % 4]
            result = ({"partitions": [{"entries": ["x" * 16384], "errors": ["gap"], "linux": {
                "assumptions": [{"ko": "가정", "en": "assumption"}]}}]} if i % 4 == 0 else
                      {"files": [{"path": f"/{i}.bin", "sha256": sha, "partial": True}], "limits": ["partial"]}
                      if i % 4 == 1 else {"verify": True} if i % 4 == 2 else {"candidates": [i]})
            c.execute("INSERT INTO jobs(case_id,kind,params,status,result,provenance,created,updated) "
                      "VALUES(1,?,?,'done',?,?,?,?)", (kind, '{"evidence_id":1}', json.dumps(result),
                                                       json.dumps({"engine": "synthetic", "input_sha256": sha}), i, i))
            c.execute("INSERT INTO audit(case_id,ts,action,detail) VALUES(1,?,'job.finish',?)", (i, str(i)))
            c.execute("INSERT INTO events(case_id,ts,description,evidence_id) VALUES(1,?,'Synthetic',1)", (i,))
    img = disk.open_image(image)
    inode = next(d["inode"] for d in disk.deleted_with_recoverability(img, OFF) if d["grade"] == "A")
    proc = psutil.Process()
    print(json.dumps(dict(n=n, initial=proc.memory_info().rss, handles=proc.num_handles(), sha=sha)), flush=True)

    def recover():
        f, = disk.recover(img, OFF, [inode], root / f"out-{time.monotonic_ns()}", image)
        assert digest(f["out"]) == f["sha256"]
        return {k: v for k, v in f.items() if k != "out"}

    def measure(label, fn):
        def encode():
            x = fn()
            if hasattr(x, "body"):
                return x.body
            if isinstance(x, str):
                return x.encode()
            return json.dumps(x, ensure_ascii=False, separators=(",", ":")).encode()

        counts = [0, 0, 0]
        def trace(sql):
            counts[0] += 1
        loads = json.loads

        def counted(s, *args, **kwargs):
            counts[1] += 1
            counts[2] += len(s)
            return loads(s, *args, **kwargs)

        gc.collect()
        start = time.perf_counter()
        first = encode()
        cold = time.perf_counter() - start
        c.set_trace_callback(trace)
        json.loads = counted
        try:
            probe = encode()
        finally:
            json.loads = loads
            c.set_trace_callback(None)
        size = len(probe)
        del first
        if label == "report":
            normalized = re.sub(rb"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", b"CLOCK", probe)
        else:
            obj = loads(probe)
            if label in ("view", "context", "workspace", "export"):
                obj["evidence"][0]["path"] = "case.img"
                if label == "export":
                    assert len(obj["audit"]) == (n if hasattr(api, "case_context") else min(200, n))
                    obj["audit"] = obj["audit"][:200]
                if label == "workspace":
                    if "counts" in obj:
                        assert obj["counts"]["total"] == obj["counts"]["done"] == n
                        assert obj.pop("audit_count") == n
                        obj.pop("counts")
                    else:
                        assert len(obj["jobs"]) == n
                    obj.pop("jobs")
                if label == "context":
                    obj = {k: v for k, v in obj.items() if k not in ("jobs", "notes", "audit")}
            normalized = json.dumps(obj, sort_keys=True).encode()
            del obj
        fingerprint = hashlib.sha256(normalized).hexdigest()
        del probe, normalized
        wall, cpu = [], []
        for i in range(5):
            gc.collect()
            t, u = time.perf_counter(), time.process_time()
            payload = encode()
            cpu.append((time.process_time() - u) * 1000)
            wall.append((time.perf_counter() - t) * 1000)
            del payload
        gc.collect()
        print(json.dumps(dict(n=n, op=label, cold_ms=round(1000*cold, 2), median=round(statistics.median(wall), 3),
                              sd=round(statistics.pstdev(wall), 3), cpu_mean=round(statistics.mean(cpu), 3),
                              sql=counts[0], loads=counts[1], decoded=counts[2], size=size, sha=fingerprint,
                              rss=proc.memory_info().rss, peak=proc.memory_info().peak_wset, handles=proc.num_handles())), flush=True)

    measure("context", lambda: getattr(api, "case_context", api.case_view)(1))
    measure("workspace", lambda: getattr(api, "workspace", api.case_view)(1))
    measure("twin", lambda: jobs.running_twin("recover_deleted", {"evidence_id": 1}, 1))
    measure("report", lambda: api.report(1))
    measure("view", lambda: api.case_view(1))
    measure("outputs", lambda: api.case_files(1))
    measure("search", lambda: api.search(1, "F000101"))
    measure("list", lambda: disk.list_files(img, OFF))
    measure("recover", recover)
    measure("export", lambda: api.export_json(1))
    assert sha == digest(image)
    c.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="dfc-history-") as td:
        assert Path(td).drive.lower() == "c:" and shutil.disk_usage(td).free > 15 << 30
        main(Path(td), int(sys.argv[1]))
        gc.collect()
