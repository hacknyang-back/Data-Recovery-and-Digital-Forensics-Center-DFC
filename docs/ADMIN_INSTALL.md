# Ubuntu 설치 가이드

DFC는 Python 3.12 이상을 요구합니다. Ubuntu 24.04에서는 배포판 Python을 사용할 수 있습니다. Ubuntu 22.04에서는 아래의 사용자 전용 Python으로 설치할 수 있습니다. 설치 스크립트는 현재 체크아웃의 `.venv`와 `frontend/node_modules`에 의존성을 설치하고 UI를 빌드합니다.

## 선행 패키지

```bash
sudo apt-get update
sudo apt-get install -y git ca-certificates python3 python3-venv python3-dev build-essential
```

Vite를 빌드하려면 Node.js 22.12 이상 또는 20.19 이상인 20.x와 npm이 필요합니다. Node.js가 없다면 nvm을 사용자 계정에 설치한 뒤 `nvm install 26.14.0`과 `nvm use 26.14.0`을 실행하세요. 다른 제품의 Node.js 설정은 그대로 둘 수 있습니다. [nvm 설치 방법](https://github.com/nvm-sh/nvm#installing-and-updating)

```bash
python3 --version
node --version
npm --version
./scripts/install.sh
./scripts/run.sh
```

설치 시 PyPI와 npm 레지스트리에 접속합니다. 직접 Python 의존성과 npm 잠금 파일은 저장소에 포함됩니다. Python 전이 의존성과 Ubuntu 패키지 버전은 설치 시점의 저장소 상태에 따라 달라질 수 있습니다.

## Ubuntu 22.04에서 Python 3.12 사용

배포판 Python은 그대로 두고, 사용자 디렉터리에 uv와 DFC 전용 Python을 설치합니다. 새 DFC 체크아웃에서 다음을 실행합니다.

```bash
python3 -m venv "$HOME/.local/share/dfc/bootstrap"
"$HOME/.local/share/dfc/bootstrap/bin/python" -m pip install uv
export UV_PYTHON_INSTALL_DIR="$HOME/.local/share/dfc/python"
"$HOME/.local/share/dfc/bootstrap/bin/uv" python install 3.12
export DFC_PYTHON="$("$HOME/.local/share/dfc/bootstrap/bin/uv" python find --managed-python 3.12)"
./scripts/install.sh
./scripts/run.sh
```

기존 DFC 체크아웃에 Python 3.10으로 만든 `.venv`가 있으면 `mv -T -n .venv .venv-py310`으로 이름을 바꾼 뒤 다시 설치하세요.

## 선택 엔진 및 전체 실습

Ubuntu 24.04에서는 아래 순서대로 새로 설치해 전체 시험까지 확인했습니다(2026-12-23). Ubuntu 패키지 목록을 갱신한 뒤 다음 패키지를 설치하면 NTFS·FAT32·ext4 실습, 블록 맵, 네트워크 분석, 외부 복구·이미징 도구를 사용할 수 있습니다. TShark 설치 중 패킷 캡처 권한을 묻는 경우, 저장된 PCAP 분석만 필요하면 비관리자 캡처 권한을 줄 필요가 없습니다.

```bash
sudo apt-get install -y mtools gdisk ntfs-3g e2fsprogs libfaketime sleuthkit tshark \
  testdisk gddrescue ewf-tools smartmontools libimage-exiftool-perl
./scripts/test.sh
```

Ubuntu 22.04에서는 `./scripts/fetch-tools.sh`로 일부 선택 엔진을 `./tools/root`에 풀어 쓸 수도 있습니다. 이 방법에는 최신 APT 패키지 목록이 필요합니다. v0.3.1부터 TShark와 그 라이브러리도 함께 받습니다. TShark는 libpcap, GLib, GnuTLS 같은 시스템 라이브러리를 그대로 쓰는데, 최소 설치 이미지에서는 `sudo apt-get install -y libbrotli1 libpcap0.8 libglib2.0-0 libxml2`가 필요할 수 있습니다. 실습 이미지를 만드는 `gdisk`, `ntfs-3g`, `e2fsprogs`는 시스템 패키지로 준비하세요. DFC는 `tools/root` 아래 엔진을 먼저 찾습니다. Plaso와 bulk_extractor는 별도 의존성이며 기본 설치와 검수에 필요하지 않습니다.

Ubuntu 22.04에서 `scripts/fetch-tools.sh`로 엔진을 준비했다면 일부 E01 시험이 직접 부르는 `ewfacquire`도 찾을 수 있게 저장소 루트에서 다음과 같이 실행하세요. 경로 설정은 이 명령에만 적용됩니다.

```bash
PATH="$PWD/tools/root/usr/bin:$PATH" \
LD_LIBRARY_PATH="$PWD/tools/root/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" \
PERL5LIB="$PWD/tools/root/usr/share/perl5" ./scripts/test.sh
```

기본 시험은 임시 자료 폴더와 합성 표본을 사용합니다. 호스트 저널을 탐색하지 않으며, 기존 `data/datasets`와 앱의 `DFC_DATASETS_DIR`도 사용하지 않습니다. 교재는 현재 저장소의 `content`에서 읽습니다.

- `systemd-journal-remote`가 `PATH` 또는 `/usr/lib/systemd`에 있고 `journalctl`이 있으면 임시 저널 700행의 시각과 메시지를 대조합니다.
- 보관 저널 대조 시험은 pytest에 `--host-journal=FILE`을 명시할 때만 실행합니다. 허가받은 `system@…journal` 일반 파일 하나를 지정하세요. 실시간 저널, 와일드카드와 심볼릭 링크는 허용하지 않습니다.
- 공개 표본 시험을 추가하려면 `DFC_TEST_DATASETS_DIR`에 준비한 표본 폴더의 절대 경로를 지정하세요. Linux CI는 내려받아 해시를 검증한 공개 표본 폴더를 일반 계정 시험에만 지정합니다.

`scripts/test.sh`의 브라우저 시험은 Playwright와 Chromium이 있을 때만 돌고, 없으면 건너뜁니다. DFC를 쓰는 데는 필요하지 않습니다.

실행 후 **엔진 상태**에서 기능별 설치 여부를 확인하세요. 다른 HackNyang 제품의 가상환경과 서비스는 그대로 두고, DFC 실행 포트와 데이터 경로가 겹치면 `DFC_PORT`와 `DFC_DATA_DIR`를 지정하세요.
