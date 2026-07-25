"""Общая фикстура тестов хуков: обход репозитория через нормализаторы.

Хаков с `sys.path` больше не нужно: каталог — обычный пакет репозитория
(`tools.hooks`), и соседние модули импортируются как из любого другого места.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping

import pytest

from tools.hooklib import hook_cli

_PROJECT_ROOT = hook_cli.project_root()


@pytest.fixture(name="unformatted_files")
def fixture_unformatted_files() -> Callable[[Mapping[str, hook_cli.Normalizer]], list[str]]:
    """Отдаёт фабрику: по набору нормализаторов — пути репозитория не в нормальной форме."""
    def collect(normalizers: Mapping[str, hook_cli.Normalizer]) -> list[str]:
        return [
            path.relative_to(_PROJECT_ROOT).as_posix()
            for path in hook_cli.iter_files(_PROJECT_ROOT, normalizers)
            if hook_cli.format_file(path, normalizers[path.suffix.lower()], write=False)
        ]

    return collect
