#!/bin/bash
# Builds the engines that have no official Windows binary, from official source, inside the project-local Cygwin
# (scripts/windows/build-engines.ps1 prepares Cygwin and the sources, then calls this script).
# usage: build-engines.sh <src dir> <output dir>
set -euo pipefail
export PATH=/usr/local/bin:/usr/bin:/usr/sbin LC_ALL=C.UTF-8
SRC=$1; OUT=$2; HERE=$(cd "$(dirname "$0")" && pwd)
jobs=${DFC_BUILD_JOBS:-$(nproc)}
[[ $jobs =~ ^[1-9][0-9]*$ ]] || { echo 'DFC_BUILD_JOBS must be a positive integer' >&2; exit 1; }
J=-j$jobs
mkdir -p "$OUT"
B=/usr/src/dfc-build; mkdir -p $B; cd $B
unpack() { rm -rf "$2"; tar xf "$SRC/$1"; cd "$2"; }

if [ ! -x "$OUT/mkntfs.exe" ]; then   # ntfs-3g: only the ntfsprogs utilities, never the FUSE driver
  unpack ntfs-3g-2026.12.17.tar.gz ntfs-3g-2026.12.17
  patch -p1 < "$HERE/patches/ntfs-3g-source-date-epoch.patch"
  # POSIX file I/O instead of the raw Win32 disk backend: these tools only ever get image files
  sed -i 's/|\*-cygwin\*)/)/' configure.ac
  ./autogen.sh
  ac_cv_header_windows_h=no ./configure --disable-ntfs-3g --disable-shared --enable-static --disable-plugins --without-uuid --disable-crypto --disable-ldconfig
  make $J -C libntfs-3g
  make $J -C ntfsprogs mkntfs.exe ntfscp.exe ntfsinfo.exe
  cp ntfsprogs/{mkntfs,ntfscp,ntfsinfo}.exe "$OUT/"; cd $B
fi
if [ ! -x "$OUT/mtools.exe" ]; then
  unpack mtools-4.0.50.tar.gz mtools-4.0.50
  ./configure --disable-floppyd; make $J mtools.exe; cp mtools.exe "$OUT/"; cd $B
fi
if [ ! -x "$OUT/debugfs.exe" ]; then
  unpack e2fsprogs-1.47.4.tar.gz e2fsprogs-1.47.4
  # same here: plain file size instead of Win32 disk ioctls
  sed -i "s/^#if defined(__CYGWIN__) .. defined (WIN32)$/#ifdef WIN32/" lib/ext2fs/getsize.c; grep -q "^#ifdef WIN32" lib/ext2fs/getsize.c
  ./configure --disable-nls --disable-fuse2fs --disable-uuidd --disable-defrag --disable-imager --disable-e2initrd-helper --without-libarchive
  make $J libs; make $J -C misc mke2fs; make $J -C debugfs debugfs
  cp misc/mke2fs* debugfs/debugfs* /tmp/ 2>/dev/null || true
  for p in misc/mke2fs debugfs/debugfs; do f=$p; [ -f $p.exe ] && f=$p.exe; cp $f "$OUT/$(basename $p).exe"; done
  cp misc/mke2fs.conf "$OUT/"; cd $B
fi
if [ ! -x "$OUT/ewfacquire.exe" ]; then
  unpack libewf-experimental-20260924.tar.gz libewf-20260924
  ./configure --disable-shared --enable-static --with-libfuse=no --without-libuuid 
  make $J
  cp ewftools/ewf{acquire,verify,info,export}.exe "$OUT/"; cd $B
fi
cp /usr/bin/ddrescue.exe /usr/sbin/smartctl.exe "$OUT/"
strip "$OUT"/*.exe
# runtime DLLs: whatever the binaries really import from Cygwin
for e in "$OUT"/*.exe; do ldd "$e"; done | awk '$3 ~ /^\/usr\/bin\// {print $3}' | sort -u | xargs -I{} cp {} "$OUT/"
# licence texts travel with the binaries
L="$OUT/licenses"; mkdir -p "$L"
lic() { local n=$1; shift; mkdir -p "$L/$n"; for f in "$@"; do [ -e "$f" ] && cp "$f" "$L/$n/"; done; ls "$L/$n" | grep -q .; }
lic ntfs-3g $B/ntfs-3g-*/COPYING $B/ntfs-3g-*/COPYING.LIB
lic mtools $B/mtools-*/COPYING
lic e2fsprogs $B/e2fsprogs-*/NOTICE
lic libewf $B/libewf-*/COPYING $B/libewf-*/COPYING.LESSER
# the Cygwin package behind every DLL and program that was copied from the distribution
for f in "$OUT"/*.dll "$OUT"/ddrescue.exe "$OUT"/smartctl.exe; do
  p=$(cygcheck -f "$(command -v "$(basename "$f")")"); echo "$(basename "$f") $p"
done | sort -u > "$OUT/cygwin-packages.txt"
cat "$OUT/cygwin-packages.txt"; ls -la "$OUT"
