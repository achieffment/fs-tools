"""Каталоги с тестами оформлены как пакеты Python.

Требование проектное, а не общее для pytest (здесь включён
`--import-mode=importlib`, которому пакеты не нужны): основной прогон линтера —
`pylint --persistent=n --recursive=y src tools tests/*`, и без `__init__.py` он
обходит дерево неполно, оставаясь при этом зелёным. Поэтому проверяются оба
каталога прогона, где лежат тесты: `tests/` и `tools/`.
"""
from __future__ import annotations

from pathlib import Path

_SCANNED_ROOTS = ("tests", "tools")


def _test_directories(root: Path) -> list[Path]:
    """Каталоги, в которых лежат тестовые модули."""
    directories = {
        path.parent
        for scanned in _SCANNED_ROOTS
        for path in (root / scanned).rglob("test_*.py")
    }
    return sorted(directories)


def test_test_directories_are_packages() -> None:
    """В каждом каталоге с тестами есть `__init__.py` — иначе pylint обойдёт дерево неполно."""
    root = Path(__file__).resolve().parents[2]
    missing = [
        directory.relative_to(root).as_posix()
        for directory in _test_directories(root)
        if not (directory / "__init__.py").exists()
    ]
    assert not missing, "Каталоги тестов без __init__.py: " + ", ".join(missing)
