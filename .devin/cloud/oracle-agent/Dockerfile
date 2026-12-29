# syntax=docker/dockerfile:1
FROM python:3.11.18-slim-trixie@sha256:460ebf263e489b10d56154d7e3f4380623a3dbbb28c1c71d49a0a9766864801d

ARG TARGETARCH
ARG NODE_VERSION=22.24.0

ENV DEBIAN_FRONTEND=noninteractive \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH=/opt/devin-cli/bin:/usr/local/bin:$PATH

RUN apt-get update && apt-get install -y --no-install-recommends \
      build-essential \
      ca-certificates \
      cargo \
      curl \
      fd-find \
      ffmpeg \
      gh \
      git \
      jq \
      openssh-client \
      pkg-config \
      ripgrep \
      rustc \
      sqlite3 \
      tmux \
      xz-utils \
    && rm -rf /var/lib/apt/lists/* \
    && if command -v fdfind >/dev/null 2>&1; then ln -sf /usr/bin/fdfind /usr/local/bin/fd; fi

RUN set -eu; \
    arch="${TARGETARCH:-$(dpkg --print-architecture)}"; \
    case "$arch" in \
      amd64) node_arch="x64"; node_sha="d97f6cf3dcda8aac8401ffc168b0e6b6debb387a10816752e40e4bc88de33fa2" ;; \
      arm64) node_arch="arm64"; node_sha="2c80687029b236cb3db838be270e061391b6cee0bf32ac9aa303a3f15c405152" ;; \
      *) echo "unsupported architecture: $arch" >&2; exit 1 ;; \
    esac; \
    archive="node-v${NODE_VERSION}-linux-${node_arch}.tar.xz"; \
    curl -fsSLO "https://nodejs.org/dist/v${NODE_VERSION}/${archive}"; \
    echo "${node_sha}  ${archive}" | sha256sum -c -; \
    tar -xJf "$archive" -C /usr/local --strip-components=1; \
    rm "$archive"; \
    node --version; \
    npm --version

RUN python -m pip install --no-cache-dir \
      pytest==9.1.1 \
      pytest-xdist==3.6.1 \
      pillow==12.2.0 \
      numpy==2.4.6 \
      tree-sitter==0.27.0 \
      tree-sitter-python==0.25.0

RUN useradd --create-home --uid 1001 --user-group --shell /bin/bash agent \
    && mkdir -p /workspace \
    && chown agent:agent /workspace \
    && git config --system safe.directory /workspace

LABEL org.opencontainers.image.title="devin-bundle-oracle-agent" \
      org.opencontainers.image.source="https://github.com/Leostruka/devin-bundle"

USER agent
WORKDIR /workspace
CMD ["bash"]
