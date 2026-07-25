"""Общий обход AST для проверок стиля: пары «путь — разобранное дерево».

Обходятся Python-файлы репозитория за вычетом служебных каталогов
(`hook_cli.SKIP_DIRECTORIES`). Модуль переносится вместе с каталогом
`tools/`, о структуре конкретного проекта ничего не зная.
"""
from __future__ import annotations

import ast
from collections.abc import Iterator
from pathlib import Path

from tools.hooklib import hook_cli


def iter_project_trees(root: Path | None = None) -> Iterator[tuple[Path, ast.AST]]:
    """Итерирует `*.py` репозитория и отдаёт пары `(путь, дерево)`."""
    base = hook_cli.project_root() if root is None else root
    for path in hook_cli.iter_paths(base, {".py"}):
        text = path.read_text(encoding="utf-8")
        try:
            yield path, ast.parse(text, filename=path.as_posix())
        except SyntaxError:
            continue
