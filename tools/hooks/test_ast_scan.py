"""Проверяет обход Python-файлов с разбором в AST.

Обход обслуживает барьеры стиля, поэтому важнее его устойчивость, чем полнота:
один нечитаемый файл не должен ронять проверку всего репозитория.
"""
from __future__ import annotations

import ast
from pathlib import Path

from tools.hooklib import ast_scan


def test_broken_file_does_not_stop_the_scan(tmp_path: Path) -> None:
    """Файл с синтаксической ошибкой пропускается — остальные всё равно разбираются."""
    (tmp_path / "целый.py").write_text("value = 1\n", encoding="utf-8")
    (tmp_path / "битый.py").write_text("def сломан(\n", encoding="utf-8")
    scanned = {path.name: tree for path, tree in ast_scan.iter_project_trees(tmp_path)}
    assert set(scanned) == {"целый.py"}
    assert isinstance(scanned["целый.py"], ast.Module)


def test_scan_skips_service_directories(tmp_path: Path) -> None:
    """Обход разделяет фильтр каталогов с остальными утилитами хуков."""
    (tmp_path / "модуль.py").write_text("", encoding="utf-8")
    cached = tmp_path / "__pycache__"
    cached.mkdir()
    (cached / "модуль.py").write_text("", encoding="utf-8")
    names = [path.name for path, _ in ast_scan.iter_project_trees(tmp_path)]
    assert names == ["модуль.py"]


def test_default_root_is_the_repository() -> None:
    """Без аргумента обход берёт корень репозитория — так его зовут барьеры."""
    scanned = [path.as_posix() for path, _ in ast_scan.iter_project_trees()]
    assert any(path.endswith("tools/hooklib/ast_scan.py") for path in scanned)
