# ─── Stage 1: Builder ─────────────────────────────────────────────────────────
FROM debian:bookworm-slim AS builder

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    python3 \
    python3-dev \
    libssl-dev \
    libsrtp2-dev \
    libasound2-dev \
    libopus-dev \
    swig \
    && rm -rf /var/lib/apt/lists/*

# pjproject-2.14.tar.gz'yi önceden indirip proje klasörüne koyun:
#   curl -L -o pjproject-2.14.tar.gz \
#     https://github.com/pjsip/pjproject/archive/refs/tags/2.14.tar.gz
COPY pjproject-2.14.tar.gz /build/
WORKDIR /build
RUN tar xf pjproject-2.14.tar.gz && mv pjproject-2.14 pjproject

WORKDIR /build/pjproject
RUN ./configure \
    --prefix=/usr/local \
    --enable-shared \
    --disable-video \
    --disable-v4l2 \
    --disable-opencore-amr \
    --disable-libyuv \
    --disable-ffmpeg \
    --with-external-srtp \
    && make -j$(nproc) dep \
    && make -j$(nproc) \
    && make install

# Python PJSUA2 binding derle
WORKDIR /build/pjproject/pjsip-apps/src/swig
RUN make python

# Derlenen .so ve .py dosyalarını tek bir staging dizinine topla
RUN PYVER=$(python3 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')") && \
    mkdir -p /pjsua2_pkg && \
    # _pjsua2.so (C extension)
    find python/build -name "_pjsua2*.so" -exec cp {} /pjsua2_pkg/ \; && \
    # pjsua2.py (Python wrapper)
    cp python/pjsua2.py /pjsua2_pkg/ && \
    echo "Staging içeriği:" && ls -la /pjsua2_pkg/

# ─── Stage 2: Runtime ─────────────────────────────────────────────────────────
FROM debian:bookworm-slim

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 \
    python3-pip \
    libssl3 \
    libsrtp2-1 \
    libasound2 \
    libopus0 \
    && rm -rf /var/lib/apt/lists/*

# PJSIP paylaşımlı kütüphaneleri kopyala
COPY --from=builder /usr/local/lib/     /usr/local/lib/
COPY --from=builder /usr/local/include/ /usr/local/include/

# pjsua2 Python modülünü site-packages'e kopyala
COPY --from=builder /pjsua2_pkg/ /usr/local/lib/python3.11/dist-packages/

RUN ldconfig

# Modülün import edildiğini doğrula (build zamanında hata varsa yakala)
RUN python3 -c "import pjsua2; print('✅ pjsua2 import OK')"

COPY app/requirements.txt /app/requirements.txt
RUN pip3 install --no-cache-dir -r /app/requirements.txt --break-system-packages

COPY app/ /app/
RUN mkdir -p /audio /logs

WORKDIR /app

ENV SIP_DOMAIN=192.168.0.35 \
    SIP_PORT=5060 \
    SIP_LOCAL_PORT=5060 \
    EXTERNAL_IP="192.168.0.125" \
    RTP_PORT_START=10000 \
    RTP_PORT_END=10100 \
    WAV_FILE=/audio/story.wav \
    API_PORT=8080 \
    LOG_LEVEL=INFO

EXPOSE 5060/udp 8080/tcp

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD wget -qO- http://localhost:8080/health || exit 1

CMD ["python3", "-u", "sip_service.py"]
