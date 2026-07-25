"""Барьер целостности: относительные ссылки в `*.md` указывают на существующие цели.

Ловит класс ошибок, который не виден при чтении диффа: файл переименован или
раздел удалён, а ссылка на него осталась. Проверяются только ссылки на файлы
репозитория — внешние URL, `mailto:` и якоря внутри страницы не трогаются.

Тест переносится вместе с пакетом `tools/hooks/` и о проекте ничего не знает.
"""
from __future__ import annotations

import re

from tools.hooklib import hook_cli

_LINK = re.compile(r"(?<!\\)\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
_SKIP_SCHEMES = ("http://", "https://", "mailto:", "tel:", "ftp://", "#")


def _targets(text: str) -> list[str]:
    """Отдаёт цели ссылок за вычетом внешних схем и чистых якорей."""
    return [
        target
        for target in _LINK.findall(text)
        if not target.startswith(_SKIP_SCHEMES)
    ]


def test_relative_links_point_to_existing_files() -> None:
    """Каждая относительная ссылка в `*.md` ведёт к существующему файлу или каталогу."""
    root = hook_cli.project_root()
    broken: list[str] = []
    for path in hook_cli.iter_paths(root, {".md"}):
        text = path.read_text(encoding="utf-8")
        for target in _targets(text):
            relative = target.split("#", 1)[0]
            if not relative:
                continue
            if not (path.parent / relative).exists():
                broken.append(f"{path.relative_to(root).as_posix()} -> {target}")
    assert not broken, "Битые относительные ссылки: " + ", ".join(broken)


def test_external_and_anchor_links_are_skipped() -> None:
    """Внешние URL и якоря внутри страницы файлами не являются и не проверяются."""
    text = "[сайт](https://example.com) [почта](mailto:a@b.c) [раздел](#обзор) [файл](README.md)"
    assert _targets(text) == ["README.md"]


def test_anchor_is_stripped_from_file_target() -> None:
    """Ссылка на раздел файла проверяется по самому файлу, якорь отбрасывается."""
    assert _targets("[правило](rules/testing.md#тесты)") == ["rules/testing.md#тесты"]
