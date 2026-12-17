"""Tests for extensions/output-evidence/store.py (issue #749, T03).

Vertical spike: content-addressed blobs, SQLite FTS5 retrieval, canary
redaction before persistence, envelope v2, overwrite refusal, FD
lifecycle, benchmark budgets (measured and recorded; asserted with CI
margin), recall precision@5 on a gold query suite.
"""
import base64
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "extensions" / "output-evidence" / "store.py"

# Canary secrets in shapes the redactor covers. These are synthetic
# fixtures, not real credentials.
CANARY_GH = "ghp_" + "A1b2C3d4E5f6G7h8" * 2  # 32 hex-ish chars after prefix
CANARY_AWS = "AKIA" + "Z" * 16
CANARY_SK = "sk-" + "x" * 32
CANARY_JWT = ("eyJ" + "a" * 20 + "." + "b" * 20 + "." + "c" * 10)
CANARY_GENERIC_VALUE = "S3cr3tV4lu3Th4tIsL0ng"
CANARY_BLOCK = ("-----BEGIN OPENSSH PRIVATE KEY-----\n"
                "c29tZS1mYWtlLWtleS1ibG9iLWNvbnRlbnQtaGVyZQ==\n"
                "-----END OPENSSH PRIVATE KEY-----")


def run_cli(root, argv, stdin=b"", expect_rc=None):
    proc = subprocess.run(
        [sys.executable, str(CLI), "--root", str(root), *argv],
        input=stdin, capture_output=True, timeout=30)
    if expect_rc is not None:
        assert proc.returncode == expect_rc, (
            "rc %d != %d\nstdout: %s\nstderr: %s"
            % (proc.returncode, expect_rc,
               proc.stdout[:500], proc.stderr[:500]))
    return proc


def parse_envelope(proc):
    return json.loads(proc.stdout.decode("utf-8", errors="replace"))


@pytest.fixture
def store(tmp_path):
    return tmp_path / "store"


def put_text(root, text, tool="exec", session="test"):
    proc = run_cli(root, ["put", "--tool", tool, "--session", session],
                   stdin=text.encode("utf-8"), expect_rc=0)
    env = parse_envelope(proc)
    assert env["ok"] is True
    assert env["api_version"] == 2
    assert env["meta"]["answered_by"]["wrapper"] == "output-evidence-store"
    return env["result"]


# -- CLI contract -----------------------------------------------------------


def test_usage_error_emits_stamped_json(store):
    proc = subprocess.run(
        [sys.executable, str(CLI), "--root", str(store), "stats", "--bogus"],
        capture_output=True, timeout=30)
    assert proc.returncode == 2
    env = parse_envelope(proc)
    assert env["ok"] is False
    assert env["status"] == "error"
    assert env["api_version"] == 2
    assert env["meta"]["answered_by"]["wrapper"] == "output-evidence-store"
    assert "unrecognized arguments" in env["result"]["error"]
    assert proc.stderr == b""


def test_global_root_accepted_after_subcommand(store):
    put_text(store, "postpositional root fixture")
    proc = subprocess.run(
        [sys.executable, str(CLI), "stats", "--root", str(store)],
        capture_output=True, timeout=30)
    assert proc.returncode == 0, proc.stderr
    env = parse_envelope(proc)
    assert env["ok"] is True
    assert env["result"]["entries"] == 1
    assert Path(env["result"]["root"]) == store


# -- happy paths ------------------------------------------------------------

def test_put_query_recall_roundtrip(store):
    res = put_text(store, "pytest fixtures explain tmp_path usage clearly")
    digest = res["sha256"]
    assert len(digest) == 64

    proc = run_cli(store, ["query", "fixtures"], expect_rc=0)
    hits = parse_envelope(proc)["result"]["hits"]
    assert any(h["sha256"] == digest for h in hits)

    proc = run_cli(store, ["recall", digest], expect_rc=0)
    env = parse_envelope(proc)
    assert env["result"]["content"] == ("pytest fixtures explain "
                                        "tmp_path usage clearly")
    assert env["result"]["encoding"] == "utf-8"


def test_recall_tail_returns_bounded_suffix(store):
    payload = "a" * 9000 + "TAIL-MARKER"
    res = put_text(store, payload)
    proc = run_cli(store, ["recall", res["sha256"], "--tail"], expect_rc=0)
    result = parse_envelope(proc)["result"]
    assert result["content"].endswith("TAIL-MARKER")
    assert result["returned_bytes"] == 8192
    assert result["truncated"] is True
    assert result["byte_range"] == {
        "start": len(payload) - 8192,
        "end_exclusive": len(payload),
        "total": len(payload),
    }
    assert result["truncation"]["omitted_prefix_bytes"] == len(payload) - 8192
    assert result["truncation"]["omitted_suffix_bytes"] == 0


def test_recall_tail_count_returns_exact_suffix(store):
    # `--tail N` matches unix intuition; reproduced live 2026-12-17 when
    # `--tail 200` died as an unrecognized argument during recall.
    payload = "x" * 5000 + "0123456789" * 30
    res = put_text(store, payload)
    proc = run_cli(store, ["recall", res["sha256"], "--tail", "200"],
                   expect_rc=0)
    result = parse_envelope(proc)["result"]
    assert result["returned_bytes"] == 200
    assert result["content"] == payload[-200:]
    assert result["byte_range"] == {
        "start": len(payload) - 200,
        "end_exclusive": len(payload),
        "total": len(payload),
    }
    assert result["truncated"] is True
    assert result["truncation"]["max_bytes"] == 200


def test_recall_tail_count_conflicts_with_max_bytes(store):
    res = put_text(store, "tail count conflict fixture")
    proc = run_cli(store, [
        "recall", res["sha256"], "--tail", "200", "--max-bytes", "100",
    ], expect_rc=2)
    env = parse_envelope(proc)
    assert env["ok"] is False
    assert "mutually exclusive" in env["result"]["error"]


def test_recall_tail_count_must_be_positive(store):
    res = put_text(store, "tail zero fixture")
    proc = run_cli(store, ["recall", res["sha256"], "--tail", "0"],
                   expect_rc=2)
    env = parse_envelope(proc)
    assert env["ok"] is False
    assert "positive" in env["result"]["error"]


def test_recall_start_returns_middle_range(store):
    payload = "0123456789" * 1000
    res = put_text(store, payload)
    proc = run_cli(store, [
        "recall", res["sha256"], "--start", "100", "--max-bytes", "25",
    ], expect_rc=0)
    result = parse_envelope(proc)["result"]
    assert result["content"] == payload[100:125]
    assert result["byte_range"] == {
        "start": 100, "end_exclusive": 125, "total": len(payload),
    }
    assert result["truncation"]["omitted_prefix_bytes"] == 100
    assert result["truncation"]["omitted_suffix_bytes"] == len(payload) - 125


def test_recall_rejects_conflicting_range_modes(store):
    res = put_text(store, "range conflict fixture")
    combos = (
        ["--full", "--start", "1"],
        ["--full", "--start", "0"],
        ["--full", "--tail"],
        ["--start", "1", "--tail"],
        ["--start", "0", "--tail"],
        ["--out", str(store / "out.txt"), "--tail"],
        ["--out", str(store / "out2.txt"), "--start", "1"],
        ["--out", str(store / "out3.txt"), "--start", "0"],
    )
    for extra in combos:
        proc = run_cli(store, ["recall", res["sha256"], *extra], expect_rc=2)
        env = parse_envelope(proc)
        assert env["ok"] is False
        assert "mutually exclusive" in env["result"]["error"]


def test_recall_rejects_invalid_start(store):
    res = put_text(store, "short range fixture")
    for start in ("-1", str(len("short range fixture") + 1)):
        proc = run_cli(store, ["recall", res["sha256"], "--start", start],
                       expect_rc=2)
        env = parse_envelope(proc)
        assert env["ok"] is False
        assert "--start" in env["result"]["error"]


def test_query_hit_carries_citation_provenance(store):
    res = put_text(store, "pytest citation provenance fixture", tool="exec", session="sess-cite")
    proc = run_cli(store, ["query", "citation"], expect_rc=0)
    hit = [h for h in parse_envelope(proc)["result"]["hits"]
           if h["sha256"] == res["sha256"]][0]
    assert hit["tool"] == "exec"
    assert hit["session"] == "sess-cite"
    assert hit["trust"] == "untrusted-tool-output"
    assert hit["rank"] is not None


def test_recall_carries_citation_provenance_and_byte_range(store):
    text = "0123456789abcdef" + chr(10)
    text = text * 1024
    res = put_text(store, text, tool="exec", session="sess-recall")
    proc = run_cli(store, ["recall", res["sha256"]], expect_rc=0)
    result = parse_envelope(proc)["result"]
    assert result["tool"] == "exec"
    assert result["session"] == "sess-recall"
    assert result["trust"] == "untrusted-tool-output"
    assert result["metadata_complete"] is True
    assert isinstance(result["ts"], float)
    assert result["redactions"] == 0
    assert result["byte_range"] == {
        "start": 0, "end_exclusive": 8192, "total": len(text.encode("utf-8"))}


def test_stats_reports_counters(store):
    put_text(store, "alpha content")
    put_text(store, "beta content")
    proc = run_cli(store, ["stats"], expect_rc=0)
    result = parse_envelope(proc)["result"]
    assert result["entries"] == 2
    assert result["blobs"] == 2
    assert result["content_bytes"] > 0
    assert result["index_bytes"] > 0


def test_dedup_same_content(store):
    text = "repeated chunk " * 100
    first = put_text(store, text)
    second = put_text(store, text)
    assert first["sha256"] == second["sha256"]
    assert second["deduped"] is True
    proc = run_cli(store, ["stats"], expect_rc=0)
    assert parse_envelope(proc)["result"]["entries"] == 1


def test_unicode_roundtrip(store):
    text = "acentuação brasileira, emoji-adjacent ☃, "
    res = put_text(store, text)
    proc = run_cli(store, ["recall", res["sha256"]], expect_rc=0)
    assert parse_envelope(proc)["result"]["content"] == text


def test_binary_roundtrip(store):
    payload = bytes(range(256)) * 8
    proc = run_cli(store, ["put"], stdin=payload, expect_rc=0)
    env = parse_envelope(proc)
    assert env["result"]["encoding"] == "binary"
    digest = env["result"]["sha256"]
    proc = run_cli(store, ["recall", digest], expect_rc=0)
    result = parse_envelope(proc)["result"]
    assert result["encoding"] == "binary"
    assert base64.b64decode(result["content"]) == payload


def test_recall_large_text_is_bounded_by_default(store):
    text = "0123456789abcdef\n" * 1024
    res = put_text(store, text)
    proc = run_cli(store, ["recall", res["sha256"]], expect_rc=0)
    result = parse_envelope(proc)["result"]
    assert result["bytes"] == len(text.encode("utf-8"))
    assert result["truncated"] is True
    assert result["returned_bytes"] == 8192
    assert len(result["content"].encode("utf-8")) == 8192
    assert result["content"].startswith(text[:128])
    assert not result["content"].endswith(text[-128:])
    assert result["truncation"]["omitted_bytes"] == result["bytes"] - 8192
    assert "--out" in result["truncation"]["complete_file_hint"]
    assert "--full" in result["truncation"]["full_inline_hint"]


def test_recall_full_returns_complete_large_text(store):
    text = "0123456789abcdef\n" * 1024
    res = put_text(store, text)
    proc = run_cli(store, ["recall", res["sha256"], "--full"], expect_rc=0)
    result = parse_envelope(proc)["result"]
    assert result["content"] == text
    assert result["returned_bytes"] == result["bytes"]
    assert result["truncated"] is False


def test_recall_max_bytes_controls_inline_budget(store):
    text = "x" * 1024
    res = put_text(store, text)
    proc = run_cli(store, ["recall", res["sha256"], "--max-bytes", "128"],
                   expect_rc=0)
    result = parse_envelope(proc)["result"]
    assert result["content"] == "x" * 128
    assert result["returned_bytes"] == 128
    assert result["truncated"] is True


def test_recall_out_writes_complete_large_blob(store):
    text = "0123456789abcdef\n" * 1024
    res = put_text(store, text)
    out = store / "complete.txt"
    proc = run_cli(store, ["recall", res["sha256"], "--out", str(out)],
                   expect_rc=0)
    result = parse_envelope(proc)["result"]
    assert result["bytes"] == len(text.encode("utf-8"))
    assert out.read_text(encoding="utf-8") == text


def test_recall_rejects_nonpositive_max_bytes(store):
    res = put_text(store, "content")
    proc = run_cli(store, ["recall", res["sha256"], "--max-bytes", "0"])
    assert proc.returncode != 0
    env = parse_envelope(proc)
    assert env["ok"] is False
    assert "max-bytes" in env["result"]["error"]


def test_large_output_64kib(store):
    text = ("line %05d of large tool output\n" % 1) * 2200  # ~64KiB
    res = put_text(store, text)
    assert res["bytes"] >= 60 * 1024
    proc = run_cli(store, ["recall", res["sha256"], "--full"], expect_rc=0)
    assert parse_envelope(proc)["result"]["content"] == text


# -- redaction: canary never persisted or returned in cleartext --------------

def _blob_bytes(store, digest):
    return (store / "blobs" / digest[:2] / digest).read_bytes()


@pytest.mark.parametrize("canary", [
    CANARY_GH, CANARY_AWS, CANARY_SK, CANARY_JWT, CANARY_BLOCK])
def test_canary_redacted_everywhere(store, canary):
    text = "deploy log start\nsecret material: %s\ndeploy log end" % canary
    res = put_text(store, text)
    assert res["redactions"] >= 1
    digest = res["sha256"]

    # 1. blob on disk never carries cleartext
    blob = _blob_bytes(store, digest)
    assert canary.split("\n")[0][:24] not in blob.decode(
        "utf-8", errors="replace") or "\n" in canary
    assert canary not in blob.decode("utf-8", errors="replace")

    # 2. recall never returns cleartext
    proc = run_cli(store, ["recall", digest], expect_rc=0)
    content = parse_envelope(proc)["result"]["content"]
    assert canary not in content
    assert "[REDACTED:" in content

    # 3. query snippets never carry cleartext (content is searchable
    # through the non-secret surrounding tokens)
    proc = run_cli(store, ["query", "deploy"], expect_rc=0)
    for hit in parse_envelope(proc)["result"]["hits"]:
        assert canary not in hit["snippet"]

    # 4. exported --out file never carries cleartext
    out = store / "export.bin"
    proc = run_cli(store, ["recall", digest, "--out", str(out)], expect_rc=0)
    assert canary.encode() not in out.read_bytes()


def test_generic_assignment_secret_redacted(store):
    text = "config: api_key=%s" % CANARY_GENERIC_VALUE
    res = put_text(store, text)
    assert res["redactions"] >= 1
    proc = run_cli(store, ["recall", res["sha256"]], expect_rc=0)
    content = parse_envelope(proc)["result"]["content"]
    assert CANARY_GENERIC_VALUE not in content
    assert "api_key=" in content  # prefix preserved for readability



def test_generic_assignment_secret_redacts_punctuation_and_json_shape(store):
    cases = [
        ("api_key=abc.def.1234567890", "abc.def.1234567890"),
        ('password="p@ss.word-with-punctuation"',
         "p@ss.word-with-punctuation"),
        ('{"token":"abcdef1234567890abcdef"}', "abcdef1234567890abcdef"),
    ]
    for text, secret in cases:
        res = put_text(store, text)
        assert res["redactions"] >= 1, text
        proc = run_cli(store, ["recall", res["sha256"]], expect_rc=0)
        content = parse_envelope(proc)["result"]["content"]
        assert secret not in content
        assert "[REDACTED:generic-secret]" in content
        blob = _blob_bytes(store, res["sha256"]).decode("utf-8")
        assert secret not in blob


def test_generic_assignment_redaction_preserves_surrounding_quotes(store):
    res = put_text(store, '{"token":"abcdef1234567890abcdef"}')
    proc = run_cli(store, ["recall", res["sha256"]], expect_rc=0)
    content = parse_envelope(proc)["result"]["content"]
    assert '"token":"[REDACTED:generic-secret]"' in content


def test_quoted_generic_assignment_secret_may_contain_spaces(store):
    secret = "correct horse battery staple 12345"
    res = put_text(store, 'password="%s"' % secret)
    assert res["redactions"] == 1
    proc = run_cli(store, ["recall", res["sha256"]], expect_rc=0)
    content = parse_envelope(proc)["result"]["content"]
    assert secret not in content
    assert 'password="[REDACTED:generic-secret]"' in content


def test_compound_generic_assignment_keys_are_redacted(store):
    cases = [
        ("client_secret=abcdef1234567890abcdef", "abcdef1234567890abcdef"),
        ("aws_secret_access_key=abcdef1234567890abcdef",
         "abcdef1234567890abcdef"),
        ('{"clientSecret":"abcdef1234567890abcdef"}',
         "abcdef1234567890abcdef"),
        ("https://example.test/callback?token=abcdef1234567890abcdef",
         "abcdef1234567890abcdef"),
    ]
    for text, secret in cases:
        res = put_text(store, text)
        assert res["redactions"] >= 1, text
        proc = run_cli(store, ["recall", res["sha256"]], expect_rc=0)
        content = parse_envelope(proc)["result"]["content"]
        assert secret not in content
        assert "[REDACTED:generic-secret]" in content


def test_bearer_authorization_is_redacted_preserving_scheme(store):
    secret = "abcdef1234567890abcdef1234567890"
    text = "Authorization: Bearer " + secret
    res = put_text(store, text)
    assert res["redactions"] >= 1
    proc = run_cli(store, ["recall", res["sha256"]], expect_rc=0)
    content = parse_envelope(proc)["result"]["content"]
    assert secret not in content
    assert "Bearer [REDACTED:bearer-token]" in content


def test_structural_secret_shapes_are_redacted_once(store):
    cases = [
        ("Authorization: Basic dXNlcjpwYXNz",
         "Authorization: Basic [REDACTED:basic-authorization]"),
        ("Proxy-Authorization: Basic dXNlcjpwYXNz",
         "Proxy-Authorization: Basic [REDACTED:basic-authorization]"),
        ("postgresql://user:secretpassword@example.com/db",
         "postgresql://user:[REDACTED:uri-userinfo-password]@example.com/db"),
        ("Cookie: sessionid=abc123456789; Path=/",
         "Cookie: sessionid=[REDACTED:cookie]; Path=/"),
        ("Set-Cookie: token=abc123456789; HttpOnly",
         "Set-Cookie: token=[REDACTED:cookie]; HttpOnly"),
    ]
    for source, expected in cases:
        res = put_text(store, source)
        assert res["redactions"] == 1, source
        proc = run_cli(store, ["recall", res["sha256"]], expect_rc=0)
        assert parse_envelope(proc)["result"]["content"] == expected
    res = put_text(store, "basic authentication text")
    assert res["redactions"] == 0


def test_short_generic_assignment_is_not_over_redacted(store):
    res = put_text(store, "token=short")
    assert res["redactions"] == 0


def test_generic_secret_redaction_characterization():
    spec = importlib.util.spec_from_file_location(
        "output_evidence_store_characterization", CLI)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    redacted = "[REDACTED:generic-secret]"
    cases = [
        ("plain output", "plain output", 0),
        ("token=short", "token=short", 0),
        ("token=123456789012345", "token=123456789012345", 0),
        ("token=1234567890123456", "token=" + redacted, 1),
        ("api_key = \"abcdefghijklmnop\"",
         "api_key = \"" + redacted + "\"", 1),
        ('{"token":"abcdef1234567890abcdef"}',
         '{"token":"' + redacted + '"}', 1),
        ("'password': 'abcdef1234567890abcdef'",
         "'password': '" + redacted + "'", 1),
        ("xsecret=abcdef1234567890abcdef",
         "xsecret=" + redacted, 1),
        ("SECRET : abcdef1234567890abcdef trailing",
         "SECRET : " + redacted + " trailing", 1),
        ("password\t=\nabcdef1234567890abcdef",
         "password\t=\n" + redacted, 1),
        ("token  \n =  abcdef1234567890abcdef",
         "token  \n =  " + redacted, 1),
        ("token = \"unterminated", "token = \"unterminated", 0),
        ("api_key=aaaaaaaaaaaaaaaa token=bbbbbbbbbbbbbbbb",
         "api_key=" + redacted + " token=" + redacted, 2),
        ("unicode api_key=abcdef1234567890abcdef café",
         "unicode api_key=" + redacted + " café", 1),
    ]
    for source, expected, count in cases:
        assert module.redact(source) == (expected, count), source


def test_dense_generic_secret_redaction_remains_exact(store):
    line = "token=abcdefghijklmnop\n"
    payload = line * 1100
    res = put_text(store, payload)
    assert res["redactions"] == 1100
    proc = run_cli(store, ["recall", res["sha256"], "--full"], expect_rc=0)
    expected = "token=[REDACTED:generic-secret]\n" * 1100
    assert parse_envelope(proc)["result"]["content"] == expected


def test_dense_false_generic_candidates_do_not_redact(store):
    payload = "token=x\n" * 2000
    res = put_text(store, payload)
    assert res["redactions"] == 0
    proc = run_cli(store, ["recall", res["sha256"], "--full"], expect_rc=0)
    assert parse_envelope(proc)["result"]["content"] == payload


def test_generic_redaction_after_length_changing_secret_redaction():
    spec = importlib.util.spec_from_file_location(
        "output_evidence_store_length_shift", CLI)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    source = CANARY_BLOCK + "\ntoken=abcdefghijklmnop\n" + "x" * 300
    redacted, count = module.redact(source)
    assert "[REDACTED:private-key]" in redacted
    assert "token=[REDACTED:generic-secret]" in redacted
    assert count == 2


@pytest.mark.parametrize("argv", [
    ["query", "anything"], ["stats"], ["gc"]])
def test_corrupt_index_returns_json_error_not_traceback(store, argv):
    put_text(store, "anything")
    (store / "index.sqlite3").write_bytes(b"not sqlite")
    proc = run_cli(store, argv)
    assert proc.returncode != 0
    assert b"Traceback" not in proc.stderr
    env = parse_envelope(proc)
    assert env["ok"] is False
    assert "sqlite error" in env["result"]["error"]


# -- contract: exit codes, overwrite refusal, validation ---------------------

@pytest.mark.parametrize("limit", ["0", "-1"])
def test_query_rejects_nonpositive_limit(store, limit):
    put_text(store, "limit validation fixture")
    proc = run_cli(store, ["query", "limit", "--limit", limit])
    assert proc.returncode != 0
    env = parse_envelope(proc)
    assert env["ok"] is False
    assert "--limit must be positive" in env["result"]["error"]


def test_recall_invalid_hash_format(store):
    proc = run_cli(store, ["recall", "not-a-hash"])
    assert proc.returncode != 0
    env = parse_envelope(proc)
    assert env["ok"] is False


def test_recall_with_corrupt_index_keeps_blob_and_marks_metadata_incomplete(store):
    res = put_text(store, "blob remains retrievable without index metadata")
    (store / "index.sqlite3").write_bytes(b"not sqlite")
    proc = run_cli(store, ["recall", res["sha256"]], expect_rc=0)
    result = parse_envelope(proc)["result"]
    assert result["content"] == "blob remains retrievable without index metadata"
    assert result["metadata_complete"] is False
    assert result["trust"] == "untrusted-tool-output"


def test_recall_rejects_corrupted_blob(store):
    res = put_text(store, "integrity evidence must match its sha256")
    digest = res["sha256"]
    blob = store / "blobs" / digest[:2] / digest
    blob.chmod(0o600)
    blob.write_bytes(b"tampered evidence")
    proc = run_cli(store, ["recall", digest])
    assert proc.returncode != 0
    env = parse_envelope(proc)
    assert env["ok"] is False
    assert "digest mismatch" in env["result"]["error"]


def test_recall_missing_blob(store):
    put_text(store, "something")
    proc = run_cli(store, ["recall", "0" * 64])
    assert proc.returncode != 0
    assert parse_envelope(proc)["ok"] is False


def test_recall_out_refuses_overwrite(store, tmp_path):
    res = put_text(store, "precious content")
    out = tmp_path / "existing.txt"
    out.write_text("do not clobber", encoding="utf-8")
    proc = run_cli(store, ["recall", res["sha256"], "--out", str(out)])
    assert proc.returncode != 0
    assert parse_envelope(proc)["ok"] is False
    assert out.read_text(encoding="utf-8") == "do not clobber"


def test_put_empty_input_fails(store):
    proc = run_cli(store, ["put"], stdin=b"")
    assert proc.returncode != 0
    assert parse_envelope(proc)["ok"] is False


def test_query_uninitialized_store(store):
    proc = run_cli(store, ["query", "anything"])
    assert proc.returncode != 0
    assert parse_envelope(proc)["ok"] is False


# -- gc ----------------------------------------------------------------------

def test_gc_dry_run_then_apply(store):
    res = put_text(store, "live content")
    # orphan a blob: insert then delete nothing - instead simulate orphan
    # by copying a foreign blob into the fanout
    orphan_digest = "ab" + "0" * 62
    orphan_dir = store / "blobs" / orphan_digest[:2]
    orphan_dir.mkdir(parents=True)
    (orphan_dir / orphan_digest).write_bytes(b"orphan")

    proc = run_cli(store, ["gc"], expect_rc=0)
    env = parse_envelope(proc)
    assert env["result"]["dry_run"] is True
    assert env["result"]["orphan_blobs"] == 1
    # dry-run must not delete
    assert (orphan_dir / orphan_digest).is_file()

    proc = run_cli(store, ["gc", "--yes"], expect_rc=0)
    env = parse_envelope(proc)
    assert env["result"]["dry_run"] is False
    assert not (orphan_dir / orphan_digest).exists()
    # live blob untouched
    assert _blob_bytes(store, res["sha256"])


# -- FD lifecycle soak ---------------------------------------------------------

def test_fd_lifecycle_soak(store):
    """CLI cycles stay covered, while the leak soak runs in-process.

    A leaked handle inside a one-shot Python subprocess disappears when
    that process exits, so hundreds of CLI repetitions mostly measure
    process startup. Twenty end-to-end cycles preserve CLI coverage;
    two hundred in-process writes/queries are the part that can actually
    accumulate leaked sqlite handles in this test process."""
    for i in range(20):
        res = put_text(store, "soak cycle %d content" % i)
        run_cli(store, ["query", "soak"], expect_rc=0)
        run_cli(store, ["recall", res["sha256"]], expect_rc=0)

    sys.path.insert(0, str(CLI.parent))
    import store as store_mod
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        fd_dir = Path("/proc/self/fd")
        fds_before = (len(list(fd_dir.iterdir()))
                      if os.name != "nt" and fd_dir.is_dir() else None)
        for i in range(200):
            result, error = store_mod.put_bytes(
                ("in-process soak %d content" % i).encode("utf-8"),
                root, tool="soak", session="fd-test")
            assert error is None
            assert result["sha256"]
            conn = store_mod._connect(root)
            conn.execute("SELECT COUNT(*) FROM entries").fetchone()
            conn.close()
        db = root / "index.sqlite3"
        if os.name == "nt":
            # deletion fails on Windows when any handle is still open
            os.remove(str(db))
            assert not db.exists()
        elif fds_before is not None:
            fds_after = len(list(fd_dir.iterdir()))
            assert fds_after <= fds_before + 1


# -- benchmarks (recorded; asserted with CI margin) ----------------------------

def test_benchmark_capture_and_query(store):
    """Capture budget applies to unique library writes at <=64KiB. Query
    remains measured through the CLI because process startup is part of the
    agent-visible recall path. Hard asserts keep 5x CI margin; exact numbers
    are printed for ledger recording."""
    spec = importlib.util.spec_from_file_location(
        "output_evidence_store_bench", CLI)
    store_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(store_mod)
    template = ("log line with realistic content and fixed-width nonce "
                "%08d" + chr(10))
    payloads = [(template % i) * 1000 for i in range(15)]  # ~63KiB each
    assert max(len(p.encode("utf-8")) for p in payloads) <= 66 * 1024
    samples = []
    for payload in payloads:
        t0 = time.perf_counter()
        result, error = store_mod.put_bytes(
            payload.encode("utf-8"), store, tool="bench", session="bench")
        assert error is None
        assert result["sha256"]
        samples.append((time.perf_counter() - t0) * 1000)
    samples.sort()
    capture_p95 = samples[int(len(samples) * 0.95) - 1]

    # scale fixture: 500 entries (kept moderate for CI time); direct writes
    # avoid spending the benchmark on 500 unrelated Python process launches.
    for i in range(500):
        result, error = store_mod.put_bytes(
            ("scale entry %d python docker git sql json "
             "kubernetes react sqlite testing %d" % (i, i * 7)).encode("utf-8"),
            store, tool="scale", session="bench")
        assert error is None
    qsamples = []
    for _ in range(15):
        t0 = time.perf_counter()
        run_cli(store, ["query", "kubernetes"], expect_rc=0)
        qsamples.append((time.perf_counter() - t0) * 1000)
    qsamples.sort()
    query_p95 = qsamples[int(len(qsamples) * 0.95) - 1]

    print(chr(10) + "BENCHMARK library_capture_p95=%.1fms "
          "cli_query_p95=%.1fms (500 entries)"
          % (capture_p95, query_p95))
    assert capture_p95 <= 100 * 5, (
        "library capture p95 %.1fms over 5x budget" % capture_p95)
    assert query_p95 <= 250 * 5, (
        "CLI query p95 %.1fms over 5x budget" % query_p95)


# -- recall precision gold suite ------------------------------------------------

GOLD_CORPUS = {
    "python-venv": "python virtualenv creation venv pip install activation",
    "python-typing": "python type hints mypy annotations generics protocol",
    "docker-build": "docker image build dockerfile layers cache multistage",
    "docker-compose": "docker compose services networks volumes orchestration",
    "git-rebase": "git rebase interactive commits history rewrite autosquash",
    "git-bisect": "git bisect binary search regression hunting blame",
    "sql-index": "sqlite index query planner covering index optimization",
    "sql-join": "sql join inner outer cross relational algebra tuples",
    "json-parse": "json parsing serialization deserialization objects arrays",
    "json-schema": "json schema validation types constraints specification",
    "k8s-pods": "kubernetes pods deployment replica containers orchestration",
    "k8s-service": "kubernetes service ingress loadbalancer cluster networking",
    "react-hooks": "react hooks usestate useeffect component lifecycle",
    "react-render": "react rendering virtual dom reconciliation fibers",
    "rust-borrow": "rust borrow checker ownership lifetimes references",
    "rust-cargo": "rust cargo crates build dependencies workspace",
    "linux-perms": "linux file permissions chmod chown octal modes",
    "linux-proc": "linux proc filesystem kernel process information",
    "ci-pipeline": "continuous integration pipeline build test deploy stages",
    "ci-cache": "ci caching dependencies artifacts incremental builds",
}

GOLD_QUERIES = [
    # (query, relevant keys)
    ("python virtualenv pip", {"python-venv"}),
    ("docker image build", {"docker-build"}),
    ("git rebase commits", {"git-rebase"}),
    ("sqlite index optimization", {"sql-index"}),
    ("kubernetes pods containers", {"k8s-pods"}),
]


def test_recall_precision_at_5(store):
    digests = {}
    for key, text in GOLD_CORPUS.items():
        res = put_text(store, text + " " + key)
        digests[key] = res["sha256"]
    precisions = []
    for query, relevant in GOLD_QUERIES:
        proc = run_cli(store, ["query", query, "--limit", "5"], expect_rc=0)
        hits = parse_envelope(proc)["result"]["hits"]
        top5_keys = {k for k, d in digests.items()
                     if d in {h["sha256"] for h in hits[:5]}}
        relevant_hits = len(top5_keys & relevant)
        # precision@5 measured against the single-doc relevance gold:
        # relevant doc present in top5 contributes 1/1 for its slot
        precisions.append(relevant_hits / max(len(relevant), 1))
    mean_precision = sum(precisions) / len(precisions)
    print("\nRECALL precision@5=%.2f" % mean_precision)
    assert mean_precision >= 0.8, "precision@5 %.2f below 0.8" % mean_precision

def test_put_writes_complete_blob_when_os_write_is_short(store, monkeypatch):
    sys.path.insert(0, str(CLI.parent))
    import store as store_mod
    payload = ("short-write regression payload " * 20).encode("utf-8")
    real_write = os.write

    def short_write(fd, data):
        return real_write(fd, data[:7])

    monkeypatch.setattr(os, "write", short_write)
    result, error = store_mod.put_bytes(payload, store)
    assert error is None
    blob = _blob_bytes(store, result["sha256"])
    assert blob == payload


def test_recall_out_writes_complete_file_when_os_write_is_short(store, monkeypatch):
    res = put_text(store, "recall short-write regression " * 20)
    expected = ("recall short-write regression " * 20).encode("utf-8")
    sys.path.insert(0, str(CLI.parent))
    import store as store_mod
    import types
    real_write = os.write

    def short_write(fd, data):
        return real_write(fd, data[:5])

    monkeypatch.setattr(os, "write", short_write)
    out = store / "recalled.bin"
    args = types.SimpleNamespace(
        root=store, sha256=res["sha256"], out=str(out), start=None,
        tail=False, max_bytes=None, full=False)
    rc = store_mod.cmd_recall(args)
    assert rc == 0
    assert out.read_bytes() == expected

def test_put_bytes_same_index_insert_race_dedupes(store, monkeypatch):
    """A concurrent writer can commit the same digest after our SELECT.

    The content-addressed blob is already correct in that case; the losing
    writer must report dedupe success instead of discarding recall metadata
    as a sqlite primary-key error.
    """
    sys.path.insert(0, str(CLI.parent))
    import store as store_mod
    calls = []

    class RacingConn:
        def execute(self, sql, params=()):
            calls.append(sql)
            if sql.startswith("SELECT 1 FROM entries"):
                class Result:
                    def fetchone(self):
                        return None
                return Result()
            if sql.startswith("INSERT INTO entries VALUES"):
                raise store_mod.sqlite3.IntegrityError(
                    "UNIQUE constraint failed: entries.sha256")
            if sql.startswith("INSERT OR IGNORE INTO entries VALUES"):
                class InsertResult:
                    rowcount = 0
                return InsertResult()
            return self

        def commit(self):
            calls.append("commit")

        def rollback(self):
            calls.append("rollback")

        def close(self):
            calls.append("close")

    monkeypatch.setattr(store_mod, "_connect", lambda root: RacingConn())
    result, error = store_mod.put_bytes(
        b"same overflow payload", store, tool="exec", session="s")
    assert error is None
    assert result["deduped"] is True
    assert not any(sql.startswith("INSERT INTO entries_fts") for sql in calls)

def test_put_bytes_connect_lock_returns_error_not_raise(store, monkeypatch):
    sys.path.insert(0, str(CLI.parent))
    import store as store_mod

    def locked_connect(root):
        raise store_mod.sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(store_mod, "_connect", locked_connect)
    result, error = store_mod.put_bytes(
        b"locked store payload", store, tool="exec", session="s")
    assert result is None
    assert "database is locked" in error

def test_put_bytes_blob_replace_race_dedupes_existing_digest(store, monkeypatch):
    sys.path.insert(0, str(CLI.parent))
    import store as store_mod
    payload = b"same overflow payload"
    real_replace = os.replace

    def replace_after_winner(src, dst):
        dst_path = Path(dst)
        if ".tmp-" in Path(src).name and not dst_path.exists():
            dst_path.write_bytes(payload)
            raise FileExistsError("concurrent winner installed blob")
        return real_replace(src, dst)

    monkeypatch.setattr(os, "replace", replace_after_winner)
    result, error = store_mod.put_bytes(
        payload, store, tool="exec", session="s")
    assert error is None
    assert result["deduped"] is True
    assert _blob_bytes(store, result["sha256"]) == payload
    assert not list(store.glob("blobs/*/*.tmp-*"))

def test_put_bytes_retries_transient_sqlite_lock(store, monkeypatch):
    sys.path.insert(0, str(CLI.parent))
    import store as store_mod
    real_connect = store_mod._connect
    calls = {"connect": 0}

    def flaky_connect(root):
        calls["connect"] += 1
        if calls["connect"] == 1:
            raise store_mod.sqlite3.OperationalError("database is locked")
        return real_connect(root)

    monkeypatch.setattr(store_mod, "_connect", flaky_connect)
    monkeypatch.setattr(store_mod.time, "sleep", lambda seconds: None)
    result, error = store_mod.put_bytes(
        b"transient lock payload", store, tool="exec", session="s")
    assert error is None
    assert calls["connect"] == 2

