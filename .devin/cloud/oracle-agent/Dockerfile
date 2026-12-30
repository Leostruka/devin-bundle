# syntax=docker/dockerfile:1
FROM python:3.11.18-slim-trixie@sha256:460ebf263e489b10d56154d7e3f4380623a3dbbb28c1c71d49a0a9766864801d

ARG TARGETARCH
ARG NODE_VERSION=22.24.0
ARG GH_VERSION=2.108.0

ENV DEBIAN_FRONTEND=noninteractive \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH=/opt/devin-cli/bin:/usr/local/bin:$PATH

RUN apt-get update && apt-get install -y --no-install-recommends \
      build-essential \
      bubblewrap \
      ca-certificates \
      cargo \
      curl \
      fd-find \
      ffmpeg \
      git \
      jq \
      openssh-client \
      pkg-config \
      ripgrep \
      rustc \
      socat \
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

# gh must expose files[].changeType and headRepository.nameWithOwner in
# `gh pr view --json` output; the Debian-packaged gh (2.46) omits both and
# silently broke deterministic merge evaluation in the lane on 2026-12-30
# (file_changetype_unknown/head_repository_mismatch fail-closed escalations).
# changeType is security-critical: without it rename/copy bypass detection
# cannot work, so a versioned pin is part of the merge-policy trust chain.
RUN set -eu; \
    arch="${TARGETARCH:-$(dpkg --print-architecture)}"; \
    case "$arch" in \
      amd64) gh_arch="amd64"; gh_sha="09e70fd99387e52be0194131aafbac111d3404970ccc0a936f77654bba5f691e" ;; \
      arm64) gh_arch="arm64"; gh_sha="46bb1b078dc84ce817b6a14dc1eeb3e1d7c7e6c16f61a84b73ed8a2f4466df02" ;; \
      *) echo "unsupported architecture: $arch" >&2; exit 1 ;; \
    esac; \
    archive="gh_${GH_VERSION}_linux_${gh_arch}.tar.gz"; \
    curl -fsSLO "https://github.com/cli/cli/releases/download/v${GH_VERSION}/${archive}"; \
    echo "${gh_sha}  ${archive}" | sha256sum -c -; \
    tar -xzf "$archive" --strip-components=2 -C /usr/local/bin \
      "gh_${GH_VERSION}_linux_${gh_arch}/bin/gh"; \
    rm "$archive"; \
    gh --version

RUN python -m pip install --no-cache-dir \
      pytest==9.1.1 \
      pytest-xdist==3.6.1 \
      pillow==12.2.0 \
      numpy==2.4.6 \
      websocket-client==1.9.2 \
      tree-sitter==0.27.0 \
      tree-sitter-python==0.25.0

RUN useradd --create-home --uid 1001 --user-group --shell /bin/bash agent \
    && mkdir -p /workspace /opt/pipeline/scripts /opt/pipeline/skills \
    && chown agent:agent /workspace \
    && git config --system safe.directory /workspace

COPY scripts/bundle_envelope.py \
      scripts/self_improvement_cloud.py \
      scripts/github_webflow_commit.py \
      scripts/agent_pipeline_preflight.py \
      scripts/agent_pipeline_controller.py \
      scripts/agent_pipeline_supervisor.py \
      scripts/agent_merge_policy.py \
      scripts/agent_merge_execute.py \
      /opt/pipeline/scripts/
COPY manifest.json /opt/pipeline/manifest.json
COPY .devin/cloud/agent-policy.json /opt/pipeline/agent-policy.json
COPY .devin/cloud/oracle-agent/devin-config.json /opt/pipeline/devin-config.json
COPY .agents/skills/lane-radar /opt/pipeline/skills/lane-radar
COPY .agents/skills/lane-implementer /opt/pipeline/skills/lane-implementer
COPY .agents/skills/lane-reviewer /opt/pipeline/skills/lane-reviewer
COPY .agents/skills/lane-merger /opt/pipeline/skills/lane-merger
COPY .agents/skills/lane-watchdog /opt/pipeline/skills/lane-watchdog
COPY .agents/skills/lane-weekly-digest /opt/pipeline/skills/lane-weekly-digest
COPY .agents/skills/lane-daily-planner /opt/pipeline/skills/lane-daily-planner

LABEL org.opencontainers.image.title="devin-bundle-oracle-agent" \
      org.opencontainers.image.source="https://github.com/Leostruka/devin-bundle"

USER agent
WORKDIR /workspace
CMD ["bash"]
