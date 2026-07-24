"""Проверяет, что список правил в `CLAUDE.md` синхронен составу каталога правил."""
from __future__ import annotations

import re
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
_NAME_RX = r"[a-z][a-z0-9-]*"


def _rule_names(directory: Path, suffix: str) -> set[str]:
    return {path.stem for path in directory.glob(f"*{suffix}")}


def _claude_md_order(text: str) -> list[str]:
    return re.findall(rf"^- \[`\.claude/rules/({_NAME_RX})\.md`\]", text, re.MULTILINE)


def test_claude_md_lists_all_rules_in_alphabetical_order() -> None:
    """`CLAUDE.md` перечисляет все `.claude/rules/*.md` в едином алфавитном порядке."""
    expected = sorted(_rule_names(_ROOT / ".claude/rules", ".md"))
    claude_order = _claude_md_order((_ROOT / "CLAUDE.md").read_text(encoding="utf-8"))

    assert sorted(claude_order) == expected, "CLAUDE.md: список правил неполон или устарел"
    assert claude_order == expected, "CLAUDE.md: порядок правил не алфавитный"


def test_rule_files_have_optional_paths_frontmatter() -> None:
    """Frontmatter правила (если присутствует) — YAML-блок с ключом `paths`."""
    for path in sorted((_ROOT / ".claude/rules").glob("*.md")):
        text = path.read_text(encoding="utf-8")
        if not text.startswith("---\n"):
            continue
        frontmatter = text.split("---", 2)[1]
        assert "paths:" in frontmatter, f"{path.name}: frontmatter без ключа paths"
