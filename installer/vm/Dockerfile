# syntax=docker/dockerfile:1
FROM debian:trixie-slim AS guest
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 python3-venv python3-xlib python3-gi gir1.2-atspi-2.0 libxtst6 \
    xauth xvfb x11-utils x11-apps openbox xterm xfonts-base fonts-dejavu-core \
    mousepad galculator pcmanfm dbus-x11 at-spi2-core ca-certificates \
    && rm -rf /var/lib/apt/lists/*
RUN --mount=type=secret,id=ca if [ -f /run/secrets/ca ]; then export PIP_CERT=/run/secrets/ca; fi; python3 -m venv --system-site-packages /opt/runtime && /opt/runtime/bin/pip install --no-cache-dir \
    fastapi==0.125.0 starlette==0.50.0 pydantic==2.11.10 Pillow==13.0.0 \
    rfc8785==0.1.4 google-re2==1.1.20251105 httpx==0.28.1 pyautogui==0.9.54
FROM debian:trixie-slim AS builder
RUN apt-get update && apt-get install -y --no-install-recommends cpio linux-image-cloud-amd64 zstd
COPY --from=guest / /rootfs/
COPY platforms/noca/controllers/computer_controller /rootfs/opt/vision/computer_controller
COPY platforms/noca/controllers/LICENSE platforms/noca/controllers/NOTICE /rootfs/opt/vision/
COPY installer/vm/init /rootfs/init
COPY installer/vm/bridge.py /rootfs/opt/vision/
COPY installer/vm/desktop /rootfs/opt/vision/
COPY installer/vm/panel /rootfs/opt/vision/
COPY installer/vm/pack.sh /pack.sh
RUN sh /pack.sh
FROM scratch AS image
COPY --from=builder /out/ /
