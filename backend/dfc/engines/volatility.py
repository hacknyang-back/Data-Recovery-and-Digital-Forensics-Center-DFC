"""Volatility 3 is not part of the Windows package: it has a licence of its own (Volatility Software License 1.0) that each user reads
and accepts. `dfc.cmd volatility --accept-license` fetches the publisher's own release and puts it into DFC's data folder. In a source
checkout pip installs it with the other requirements and nothing here is needed."""
import hashlib
import io
import shutil
import urllib.request
import zipfile

from .. import config

VERSION = "2.28.2"
URL = ("https://files.pythonhosted.org/packages/8a/26/548439f5192e496fff7f54d41d8762fa8f3712d53c8441b9f57d7c7a8310/"
       f"volatility3-{VERSION}-py3-none-any.whl")
SHA256 = "0461d6dd71b9ddbaf70c96e079c06efdf174ac65383b3dcf10dd165181fbd3c3"  # as published on PyPI
LICENSE = "https://www.volatilityfoundation.org/license/vsl-v1.0"
COMMAND = "dfc.cmd volatility"
ABOUT = f"""\
Volatility 3 {VERSION}: 메모리 이미지의 프로세스 분석에 쓰는 엔진입니다. DFC에는 들어 있지 않고, 원하는 사람만 따로 받습니다.
라이선스(Volatility Software License 1.0)를 읽고 동의하면 아래 명령을 실행하세요. PyPI의 공식 파일(1.4 MB)을 받아 SHA-256을 확인합니다.

Volatility 3 {VERSION} analyses the processes in a memory image. It is not part of DFC. Read its licence (Volatility Software
License 1.0). If you accept it, run the command below: it downloads the official file from PyPI (1.4 MB) and checks its SHA-256.

  {LICENSE}
  {COMMAND} --accept-license
"""


def folder():
    return config.DATA_DIR / "engines" / f"volatility3-{VERSION}"


def fetch():
    """Download, compare with the pinned hash, unpack. The folder appears only when it is complete."""
    dst = folder()
    if dst.exists():
        return dst
    with urllib.request.urlopen(URL, timeout=120) as r:  # noqa: S310 - fixed URL above
        data = r.read(16 << 20)
    if (sha := hashlib.sha256(data).hexdigest()) != SHA256:
        raise ValueError(f"volatility3: SHA-256 is {sha}, expected {SHA256}: not used")
    new = dst.with_name(dst.name + ".new")
    shutil.rmtree(new, ignore_errors=True)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        z.extractall(new)
    new.rename(dst)
    return dst
