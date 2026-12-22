#!/usr/bin/env bash
# User-level engine install WITHOUT sudo: download Ubuntu .debs and unpack into ./tools/root (never system-wide).
# Packages work on Ubuntu 22.04 (jammy); on other releases prefer docs/ADMIN_INSTALL.md.
set -euo pipefail
cd "$(dirname "$0")/.."
PKGS="testdisk gddrescue smartmontools libimage-exiftool-perl sleuthkit libtsk19 libvmdk1 libvhdi1 libewf2 ewf-tools libbfio1
libafflib0v5 foremost exfatprogs mtools libfaketime
tshark libwireshark15 libwiretap12 libwsutil13 libwireshark-data libsmi2ldbl libspandsp2 libbcg729-0 liblua5.2-0 libsnappy1v5
libc-ares2 libssh-gcrypt-4 libminizip1"
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
(cd "$tmp" && apt-get download $PKGS)
mkdir -p tools/root
for d in "$tmp"/*.deb; do dpkg -x "$d" tools/root; done
echo "unpacked into tools/root"; (cd backend && ../.venv/bin/python -m dfc engines)
