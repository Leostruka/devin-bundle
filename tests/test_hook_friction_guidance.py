"""Documentation contracts for recurring hook-friction avoidance."""
from pathlib import Path


def test_shell_safe_documents_interpreter_stdin_ads_boundary():
    text = Path("skills/shell-safe/SKILL.md").read_text(encoding="utf-8")
    assert "interpreter stdin" in text.lower()
    assert "NTFS ADS" in text
    assert "python - <<'PY'" in text
    assert ".devin/scratch" in text
    assert "write" in text


def test_shell_safe_documents_inline_python_encoded_exec_boundary():
    text = Path("skills/shell-safe/SKILL.md").read_text(encoding="utf-8")
    lower = text.lower()
    assert "python -c" in text
    assert "encoded" in lower
    assert "powershell|pwsh" in text
    assert ".devin/scratch" in text


def test_global_rules_document_no_emdash_in_new_prose():
    text = Path("AGENTS.md").read_text(encoding="utf-8").lower()
    assert "em-dash" in text
    assert "prose deliverables" in text
