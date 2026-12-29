"""Contract tests for the Oracle isolated agent lane assets."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def _text(path):
    return (ROOT / path).read_text(encoding="utf-8")


def test_dockerfile_pins_base_toolchain_and_unprivileged_user():
    text = _text(".devin/cloud/oracle-agent/Dockerfile")
    assert text.startswith("# syntax=docker/dockerfile:1\n")
    assert "FROM python:3.11.18-slim-trixie@sha256:460ebf263e489b10d56154d7e3f4380623a3dbbb28c1c71d49a0a9766864801d" in text
    assert "ARG NODE_VERSION=22.24.0" in text
    assert "2c80687029b236cb3db838be270e061391b6cee0bf32ac9aa303a3f15c405152" in text
    assert "d97f6cf3dcda8aac8401ffc168b0e6b6debb387a10816752e40e4bc88de33fa2" in text
    for package in ("ffmpeg", "rustc", "cargo", "gh", "git", "ripgrep", "fd-find"):
        assert f"      {package} \\\n" in text
    for requirement in (
        "pytest==9.1.1",
        "pytest-xdist==3.6.1",
        "pillow==12.2.0",
        "numpy==2.4.6",
        "tree-sitter==0.27.0",
        "tree-sitter-python==0.25.0",
    ):
        assert requirement in text
    assert "useradd --create-home --uid 1001 --user-group" in text
    assert "git config --system safe.directory /workspace" in text
    assert "USER agent" in text
    assert "credentials.toml" not in text
    assert not re.search(r"cog_[A-Za-z0-9_-]{8,}|PRIVATE KEY|github_pat_", text)


def test_compose_has_workspace_boundary_and_resource_limits():
    text = _text(".devin/cloud/oracle-agent/compose.yaml")
    assert "context: ../../.." in text
    assert "dockerfile: .devin/cloud/oracle-agent/Dockerfile" in text
    assert "source: ${ORACLE_REPO:-/home/ubuntu/devin-bundle}" in text
    assert "target: /workspace" in text
    assert "source: ${ORACLE_AGENT_HOME:-/home/ubuntu/devin-agent-home}" in text
    assert "target: /home/agent" in text
    assert "target: /opt/devin-cli" in text
    assert "target: /home/agent/.local/share/devin/credentials.toml" in text
    assert "read_only: true" in text
    assert "tmpfs:" in text
    assert "cap_drop:" in text
    assert "      - ALL" in text
    assert "no-new-privileges:true" in text
    assert "cpus: 2.0" in text
    assert "mem_limit: 8g" in text
    assert "pids_limit: 256" in text
    assert 'restart: "no"' in text
    assert "docker.sock" not in text
    assert "privileged" not in text
    assert "network_mode: host" not in text
    assert not re.search(r"cog_[A-Za-z0-9_-]{8,}|PRIVATE KEY|github_pat_", text)


def test_oracle_lane_assets_do_not_use_em_or_en_dash():
    for path in (
        ".devin/cloud/oracle-agent/Dockerfile",
        ".devin/cloud/oracle-agent/compose.yaml",
    ):
        text = _text(path)
        assert "\u2014" not in text, path
        assert "\u2013" not in text, path
