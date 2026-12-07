"""Documentation contract for provider prompt-prefix caching guidance."""
from pathlib import Path


def test_context_hygiene_documents_stable_cache_prefixes():
    text = Path("skills/context-hygiene/SKILL.md").read_text(encoding="utf-8")
    assert "first differing token" in text
    assert "stable" in text and "volatile" in text
    assert "tools`, `system`, and `messages`" in text
    assert "total_cached_tokens" in text
