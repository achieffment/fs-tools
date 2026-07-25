"""Барьер структуры Claude-конфига: `CLAUDE.md` и файлы `.claude/rules/*.md`.

Проверяет форму, а не содержание: состав и порядок списка правил, обязательные
разделы справочника, скелет файла-правила. Это ровно те расхождения, которые
раньше находились только вручную на очередном аудите.

Тест переносится вместе с пакетом `tools/hooks/`: имена проекта в нём не
упоминаются, конфигурируется он константами ниже.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from tools.hooklib import hook_cli

REQUIRED_SECTIONS = (
    "## Обзор",
    "## Роль",
    "## Правила проекта",
    "## Рабочий процесс",
    "## Границы",
    "## Коммуникация",
)
_RULE_LINK = re.compile(r"^- \[`\.claude/rules/([a-z][a-z0-9-]*)\.md`\]", re.MULTILINE)


def _rules_directory() -> Path:
    """Каталог правил; в проекте без него проверять нечего — тест пропускается."""
    directory = hook_cli.project_root() / ".claude" / "rules"
    if not directory.is_dir():
        pytest.skip("в проекте нет каталога .claude/rules")
    return directory


def _guide_text() -> str:
    """Текст справочника; без него проверять нечего — тест пропускается."""
    guide = hook_cli.project_root() / "CLAUDE.md"
    if not guide.is_file():
        pytest.skip("в проекте нет CLAUDE.md")
    return guide.read_text(encoding="utf-8")


def test_guide_lists_every_rule_in_alphabetical_order() -> None:
    """Список правил в `CLAUDE.md` перечисляет весь каталог и держит алфавитный порядок."""
    expected = sorted(path.stem for path in _rules_directory().glob("*.md"))
    listed = _RULE_LINK.findall(_guide_text())
    assert sorted(listed) == expected, (
        "CLAUDE.md: список правил разошёлся с каталогом; "
        f"лишние: {sorted(set(listed) - set(expected))}, "
        f"пропущены: {sorted(set(expected) - set(listed))}"
    )
    assert listed == expected, "CLAUDE.md: порядок правил не алфавитный"


def test_guide_has_required_sections_in_order() -> None:
    """Обязательные разделы справочника присутствуют и идут в каноническом порядке."""
    text = _guide_text()
    positions = {section: text.find(f"\n{section}") for section in REQUIRED_SECTIONS}
    missing = [section for section, position in positions.items() if position < 0]
    assert not missing, f"CLAUDE.md: нет разделов {missing}"
    order = [positions[section] for section in REQUIRED_SECTIONS]
    assert order == sorted(order), f"CLAUDE.md: разделы не в порядке {list(REQUIRED_SECTIONS)}"


def test_guide_starts_with_title_and_intro() -> None:
    """Первая строка — заголовок первого уровня, за ним одна интро-строка до `## Обзор`."""
    lines = [line for line in _guide_text().splitlines() if line.strip()]
    assert lines[0].startswith("# "), "CLAUDE.md: первая строка — не заголовок первого уровня"
    assert lines[1] and not lines[1].startswith("#"), "CLAUDE.md: нет интро-строки после заголовка"
    assert lines[2] == "## Обзор", "CLAUDE.md: между интро и `## Обзор` есть лишний текст"


def test_rule_files_follow_skeleton() -> None:
    """Каждое правило: опциональный frontmatter с `paths`, затем `# Заголовок` и интро-абзац."""
    problems: list[str] = []
    for path in sorted(_rules_directory().glob("*.md")):
        text = path.read_text(encoding="utf-8")
        if text.startswith("---\n"):
            frontmatter = text.split("---", 2)[1]
            if "paths:" not in frontmatter:
                problems.append(f"{path.name}: frontmatter без ключа paths")
            text = text.split("---", 2)[2]
        lines = [line for line in text.splitlines() if line.strip()]
        if not lines or not lines[0].startswith("# "):
            problems.append(f"{path.name}: нет заголовка `# ` в начале")
            continue
        if len(lines) < 2 or lines[1].startswith("#"):
            problems.append(f"{path.name}: нет интро-абзаца после заголовка")
    assert not problems, "Скелет правил нарушен: " + "; ".join(problems)


def test_rule_names_are_kebab_case() -> None:
    """Имена правил — kebab-case: по ним строится и список в справочнике, и ссылки."""
    invalid = [
        path.name
        for path in sorted(_rules_directory().glob("*.md"))
        if not re.fullmatch(r"[a-z][a-z0-9-]*\.md", path.name)
    ]
    assert not invalid, f"Имена правил вне kebab-case: {invalid}"
