"""Python 3.11 floor compatibility audit regression tests."""

from audit_checks import m_contract
from audit_checks._ctx import Ctx


def test_c44_flags_write_text_newline_as_313_plus(tmp_path, monkeypatch):
    """Path.write_text(newline=) crashes on the supported 3.11 floor; the
    audit already caught read_text(newline=) but missed the write-side twin."""
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "bad.py").write_text(
        "from pathlib import Path\n"
        "Path('x').write_text('x', encoding='utf-8', newline='\\n')\n",
        encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    ctx = Ctx()
    m_contract.c44(ctx)
    assert any("write_text(newline=) is 3.13+" in e for e in ctx.errors)


def test_c44_flags_syntax_newer_than_floor(tmp_path, monkeypatch):
    """Newer grammar must be rejected even when the audit itself runs on a
    newer interpreter than the supported 3.11 floor."""
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "new_syntax.py").write_text("type X = int\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    ctx = Ctx()
    m_contract.c44(ctx)
    assert any("syntax newer than the 3.11 floor" in e and "new_syntax.py" in e
               for e in ctx.errors)
