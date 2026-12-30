"""Contract tests for the Oracle isolated agent lane assets."""
import json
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
    for package in ("ffmpeg", "rustc", "cargo", "git", "ripgrep", "fd-find", "bubblewrap", "socat"):
        assert f"      {package} \\\n" in text
    # gh is never the stale Debian apt build: merge evaluation requires
    # files[].changeType and headRepository.nameWithOwner, both missing from
    # gh 2.46 (probed on Oracle arm64 lane 2026-12-30). The pinned binary
    # install is part of the merge-policy trust chain because changeType
    # backs rename/copy bypass detection.
    assert "      gh \\\n" not in text
    assert "ARG GH_VERSION=2.108.0" in text
    assert "cli/cli/releases/download/v${GH_VERSION}" in text
    assert "09e70fd99387e52be0194131aafbac111d3404970ccc0a936f77654bba5f691e" in text
    assert "46bb1b078dc84ce817b6a14dc1eeb3e1d7c7e6c16f61a84b73ed8a2f4466df02" in text
    for requirement in (
        "pytest==9.1.1",
        "pytest-xdist==3.6.1",
        "websocket-client==1.9.2",
        "tree-sitter==0.27.0",
        "tree-sitter-python==0.25.0",
    ):
        assert requirement in text
    blueprint = _text(".devin/blueprint.yaml")
    for shared in ("pillow==", "numpy=="):
        docker_pin = re.search(re.escape(shared) + r"[0-9.]+", text).group(0)
        assert docker_pin in blueprint, "lane/CI validation divergence: " + docker_pin
    assert "useradd --create-home --uid 1001 --user-group" in text
    assert "git config --system safe.directory /workspace" in text
    assert "scripts/self_improvement_cloud.py" in text
    assert "scripts/github_webflow_commit.py" in text
    assert "/opt/pipeline/scripts/" in text
    assert "COPY manifest.json /opt/pipeline/manifest.json" in text
    assert "COPY .devin/cloud/agent-policy.json /opt/pipeline/agent-policy.json" in text
    assert "COPY .devin/cloud/oracle-agent/devin-config.json /opt/pipeline/devin-config.json" in text
    assert "COPY .agents/skills/lane-merger /opt/pipeline/skills/lane-merger" in text
    assert "COPY .agents/skills/lane-daily-planner /opt/pipeline/skills/lane-daily-planner" in text
    assert "USER agent" in text
    assert "credentials.toml" not in text
    assert not re.search(r"cog_[A-Za-z0-9_-]{8,}|PRIVATE KEY|github_pat_", text)


def test_compose_has_workspace_boundary_and_resource_limits():
    text = _text(".devin/cloud/oracle-agent/compose.yaml")
    assert "context: ../../.." in text
    assert "dockerfile: .devin/cloud/oracle-agent/Dockerfile" in text
    assert "source: ${ORACLE_REPO:-/home/ubuntu/devin-bundle-lane}" in text
    assert text.count("target: /workspace\n        read_only: true") == 2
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
    assert "  supervisor:" in text
    assert "      - pipeline" in text
    assert "      - /opt/pipeline/scripts/agent_pipeline_supervisor.py" in text
    assert "      - /opt/pipeline/agent-policy.json" in text
    assert "      - --execute" in text
    assert "      - Leostruka/devin-bundle" in text
    assert "restart: unless-stopped" in text
    assert "docker.sock" not in text
    assert "privileged" not in text
    assert "network_mode: host" not in text
    assert not re.search(r"cog_[A-Za-z0-9_-]{8,}|PRIVATE KEY|github_pat_", text)


def test_compose_nested_sandbox_tradeoff_is_bounded():
    """bwrap (required by `devin --sandbox`, itself required by autonomous
    permission mode) cannot create namespaces under docker-default seccomp,
    and docker-default AppArmor denies the mount propagation change bwrap
    needs (MS_SLAVE recursion returns EACCES). The lane therefore relaxes
    exactly two host-level confinements while keeping every other boundary:
    cap_drop ALL + no-new-privileges mean mount syscalls still fail outside
    child user namespaces, so the relaxation is bounded to namespace-scoped
    operations inside the container. Evidence: Oracle deployment probes
    2026-12-29 (strace clone EPERM, mount MS_SLAVE EACCES)."""
    text = _text(".devin/cloud/oracle-agent/compose.yaml")
    assert text.count("apparmor=unconfined") == 2
    assert text.count("ORACLE_SECCOMP_PROFILE") == 2
    assert "seccomp-userns.json" in text
    # systempaths: docker masks /proc submounts, and a masked proc cannot be
    # remounted inside child namespaces; the CLI sandbox mounts a fresh proc.
    # Reads of unmasked kernel paths still require capabilities the container
    # dropped, so the relaxation is bounded the same way.
    assert text.count("systempaths=unconfined") == 2
    # the relaxation is only acceptable while these compensating controls hold
    assert "no-new-privileges:true" in text
    assert "      - ALL" in text
    assert "privileged" not in text


def test_vendored_seccomp_profile_allows_namespaces_and_mounts():
    profile = json.loads(_text(".devin/cloud/oracle-agent/seccomp-userns.json"))
    base = profile["syscalls"][0]["names"]
    for required in ("unshare", "mount", "umount2", "pivot_root", "clone3"):
        assert required in base, f"{required} missing from base allowlist"
    clone_blocks = [
        block for block in profile["syscalls"]
        if "clone" in (block.get("names") or [])
    ]
    assert any(not block.get("args") for block in clone_blocks), (
        "no unconditional clone rule: namespaced clone() would be filtered"
    )
    assert profile.get("defaultAction") == "SCMP_ACT_ERRNO"


def test_immutable_devin_config_grants_only_tmp_write_scope():
    config = json.loads(_text(".devin/cloud/oracle-agent/devin-config.json"))
    permissions = config["permissions"]
    assert "Write(/tmp/**)" in permissions["allow"]
    assert not any(item.startswith("Write(/workspace") for item in permissions["allow"])
    assert "Read(/home/agent/.local/share/devin/credentials.toml)" in permissions["deny"]
    assert "Write(/home/agent/.local/share/devin/**)" in permissions["deny"]
    assert "Write(/opt/**)" in permissions["deny"]
    # basename secret-write denies (Write(**/.env*), Write(**/credentials*)) are
    # deliberately absent: lane implementers must run the pytest suite, whose
    # fixtures write .env/credentials files under /tmp - a basename deny would
    # produce phantom failures. Real secrets are protected by exact-path
    # denies plus read-only mounts; /tmp holds no real secrets.
    assert not any(".env" in item or "credentials*" in item for item in permissions["deny"])
    assert "cog_" not in json.dumps(config)
    assert "github_pat_" not in json.dumps(config)


def test_dockerignore_reduces_context_and_excludes_secret_material():
    text = _text(".dockerignore")
    for required in (
        ".git/",
        ".worktrees/",
        "credentials.toml",
        "mcp_config.json",
        ".env",
        "**/.venv/",
        "**/__pycache__/",
    ):
        assert required in text
    assert ".agents/" not in text
    assert ".devin/cloud/" not in text
    assert "scripts/" not in text


def test_oracle_lane_assets_do_not_use_em_or_en_dash():
    for path in (
        ".devin/cloud/oracle-agent/Dockerfile",
        ".devin/cloud/oracle-agent/compose.yaml",
    ):
        text = _text(path)
        assert "\u2014" not in text, path
        assert "\u2013" not in text, path


def test_policy_wires_daily_planner_role_and_model():
    """The daily planner is the only lane role deliberately running the
    strongest model: once per day, advisory-only, bounded session. The
    skill it loads must exist and stay advisory (no queue mutation), and
    the supervisor slot config must be present so catch-up scheduling
    works after lane downtime."""
    policy = json.loads(_text(".devin/cloud/agent-policy.json"))
    role = policy["roles"]["daily-planner"]
    assert role["model"] == "swe-2-1-max"
    assert role["advisory_only"] is True
    assert policy["oracle"]["daily_planner_slot_utc"] == "09:00"
    skill = _text(".agents/skills/lane-daily-planner/SKILL.md")
    assert "name: lane-daily-planner" in skill
    assert "advisory only" in skill.lower()
    assert "<!-- planner:YYYY-MM-DD -->" in skill
    assert "no decision needed" in skill
    controller = _text("scripts/agent_pipeline_controller.py")
    assert '"daily-planner": "lane-daily-planner"' in controller
    assert '"daily-planner"' in controller
    supervisor = _text("scripts/agent_pipeline_supervisor.py")
    assert "daily-planner" in supervisor
    assert "latest_planner_slot" in supervisor
