//! Block search for `backend/dfc/carve.py`: reads one block of a raw image and says where headers, footers and boot sectors are.
//! Called from several Python threads at once; each keeps its own buffer. What the finds mean is decided in Python, the same way for both engines.
//! A result below zero is an error and the caller searches that block itself, so an unreadable sector is treated in one place only.
use aho_corasick::{packed, AhoCorasick, Input, MatchKind};
use std::cell::RefCell;
use std::panic::{catch_unwind, AssertUnwindSafe};

const SECTOR: usize = 512;
const UNREADABLE: i64 = -1;
const PANIC: i64 = -2;

pub struct Finder {
    marks: Vec<Vec<u8>>,
    jpeg: usize, // number of the mark whose fourth byte is checked too, or usize::MAX
    next: Vec<u8>,
    simd: Option<packed::Searcher>,
    any: AhoCorasick,
}

impl Finder {
    fn new(marks: Vec<Vec<u8>>, jpeg: usize, next: Vec<u8>) -> Option<Self> {
        let mut b = packed::Config::new().builder();
        b.extend(&marks);
        let any = AhoCorasick::builder().match_kind(MatchKind::LeftmostFirst).build(&marks).ok()?;
        Some(Finder { simd: b.build(), marks, jpeg, next, any })
    }

    fn start(&self, buf: &[u8], from: usize) -> Option<usize> {
        match &self.simd {
            Some(s) => s.find_in(buf, (from..buf.len()).into()).map(|m| m.start()),
            None => self.any.find(Input::new(buf).range(from..)).map(|m| m.start()),
        }
    }

    /// Every place before `chunk` where a mark stands, as place << 8 | number of the mark. Returns how many there are, even beyond `out`.
    fn find(&self, buf: &[u8], chunk: usize, out: &mut [u64]) -> i64 {
        let (mut n, mut at) = (0, 0);
        while let Some(i) = self.start(buf, at) {
            if i >= chunk {
                break;
            }
            for (k, m) in self.marks.iter().enumerate() {
                if buf[i..].starts_with(m) && (k != self.jpeg || buf.get(i + 3).is_some_and(|b| self.next.contains(b))) {
                    if n < out.len() {
                        out[n] = (i as u64) << 8 | k as u64;
                    }
                    n += 1;
                }
            }
            at = i + 1;
        }
        n as i64
    }
}

/// Sectors that look like a boot sector (number << 1) or hold the ext magic (number << 1 | 1).
fn sectors(buf: &[u8], out: &mut [u64]) -> i64 {
    let mut n = 0;
    let mut put = |v: u64| {
        if n < out.len() {
            out[n] = v;
        }
        n += 1;
    };
    for (i, s) in buf.chunks_exact(SECTOR).enumerate() {
        if s[510] == 0x55 && s[511] == 0xAA && (&s[3..11] == b"NTFS    " || &s[54..59] == b"FAT16" || &s[54..59] == b"FAT12" || &s[82..87] == b"FAT32") {
            put((i as u64) << 1);
        }
        if s[56] == 0x53 && s[57] == 0xEF {
            put((i as u64) << 1 | 1);
        }
    }
    n as i64
}

#[cfg(windows)]
fn read_at(file: isize, buf: &mut [u8], off: u64) -> bool {
    use std::os::windows::{fs::FileExt, io::FromRawHandle};
    let f = std::mem::ManuallyDrop::new(unsafe { std::fs::File::from_raw_handle(file as _) });
    fill(buf, off, |b, o| f.seek_read(b, o))
}

#[cfg(unix)]
fn read_at(file: isize, buf: &mut [u8], off: u64) -> bool {
    use std::os::unix::{fs::FileExt, io::FromRawFd};
    let f = std::mem::ManuallyDrop::new(unsafe { std::fs::File::from_raw_fd(file as _) });
    fill(buf, off, |b, o| f.read_at(b, o))
}

fn fill(buf: &mut [u8], off: u64, read: impl Fn(&mut [u8], u64) -> std::io::Result<usize>) -> bool {
    let mut got = 0;
    while got < buf.len() {
        match read(&mut buf[got..], off + got as u64) {
            Ok(0) => return false,
            Ok(n) => got += n,
            Err(e) if e.kind() == std::io::ErrorKind::Interrupted => {}
            Err(_) => return false,
        }
    }
    true
}

thread_local!(static BUFFER: RefCell<Vec<u8>> = const { RefCell::new(Vec::new()) });

fn with_block(file: isize, off: u64, len: usize, work: impl FnOnce(&[u8]) -> i64) -> i64 {
    catch_unwind(AssertUnwindSafe(|| {
        BUFFER.with(|b| {
            let mut b = b.borrow_mut();
            if b.len() < len {
                b.resize(len, 0);
            }
            if read_at(file, &mut b[..len], off) { work(&b[..len]) } else { UNREADABLE }
        })
    }))
    .unwrap_or(PANIC)
}

/// Version of this interface: Python refuses a module that answers something else.
#[no_mangle]
pub extern "C" fn dfc_scan_version() -> u32 {
    1
}

/// # Safety
/// `marks` holds the marks one after another, `lens` their `n` lengths, `next` its `n_next` bytes.
#[no_mangle]
pub unsafe extern "C" fn dfc_finder_new(marks: *const u8, lens: *const u32, n: usize, jpeg: usize, next: *const u8, n_next: usize) -> *mut Finder {
    catch_unwind(|| {
        let lens = std::slice::from_raw_parts(lens, n);
        let mut at = 0;
        let marks = lens.iter().map(|&l| {
            let m = std::slice::from_raw_parts(marks.add(at), l as usize).to_vec();
            at += l as usize;
            m
        });
        Finder::new(marks.collect(), jpeg, std::slice::from_raw_parts(next, n_next).to_vec()).map_or(std::ptr::null_mut(), |f| Box::into_raw(Box::new(f)))
    })
    .unwrap_or(std::ptr::null_mut())
}

/// # Safety
/// `f` comes from `dfc_finder_new` and is not used afterwards.
#[no_mangle]
pub unsafe extern "C" fn dfc_finder_free(f: *mut Finder) {
    if !f.is_null() {
        drop(Box::from_raw(f));
    }
}

/// # Safety
/// `f` comes from `dfc_finder_new`, `file` is an open handle or descriptor, `out` has room for `cap` numbers.
#[no_mangle]
pub unsafe extern "C" fn dfc_find_file(f: *const Finder, file: isize, off: u64, len: usize, chunk: usize, out: *mut u64, cap: usize) -> i64 {
    with_block(file, off, len, |b| (*f).find(b, chunk, std::slice::from_raw_parts_mut(out, cap)))
}

/// # Safety
/// The same for a block that Python has read.
#[no_mangle]
pub unsafe extern "C" fn dfc_find_bytes(f: *const Finder, buf: *const u8, len: usize, chunk: usize, out: *mut u64, cap: usize) -> i64 {
    catch_unwind(AssertUnwindSafe(|| (*f).find(std::slice::from_raw_parts(buf, len), chunk, std::slice::from_raw_parts_mut(out, cap)))).unwrap_or(PANIC)
}

/// # Safety
/// As `dfc_find_file`.
#[no_mangle]
pub unsafe extern "C" fn dfc_sectors_file(file: isize, off: u64, len: usize, out: *mut u64, cap: usize) -> i64 {
    with_block(file, off, len, |b| sectors(b, std::slice::from_raw_parts_mut(out, cap)))
}

/// # Safety
/// As `dfc_find_bytes`.
#[no_mangle]
pub unsafe extern "C" fn dfc_sectors_bytes(buf: *const u8, len: usize, out: *mut u64, cap: usize) -> i64 {
    catch_unwind(AssertUnwindSafe(|| sectors(std::slice::from_raw_parts(buf, len), std::slice::from_raw_parts_mut(out, cap)))).unwrap_or(PANIC)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn overlapping_marks_and_the_edge_of_the_block() {
        let f = Finder::new(vec![b"\xff\xd8\xff".to_vec(), b"PK\x03\x04".to_vec(), b"PK".to_vec()], 0, vec![0xe0, 0xd8]).unwrap();
        let mut out = [0; 8];
        let b = b"\xff\xd8\xff\xd8\xff\xe0PK\x03\x04";
        assert_eq!(f.find(b, b.len(), &mut out), 4);
        assert_eq!(out[..4], [0, 2 << 8, 6 << 8 | 1, 6 << 8 | 2]);
        assert_eq!(f.find(b, 6, &mut out), 2);
        assert_eq!(f.find(b, b.len(), &mut out[..1]), 4);
    }
}
