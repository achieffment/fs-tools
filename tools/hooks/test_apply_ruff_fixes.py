"""Проверяет обёртку над `ruff`: поиск инструмента и безопасное поведение без него."""
from __future__ import annotations

from pathlib import Path

import pytest

from tools.hooklib import hook_cli
from tools.hooks import apply_ruff_fixes


def test_missing_paths_are_not_run() -> None:
    """Несуществующие пути отбрасываются: запускать `ruff` не по чему."""
    assert apply_ruff_fixes.fix_paths([Path("нет-такого-файла.py")]) == 0


def test_absent_ruff_is_not_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """Проект без `ruff` — не сбой: хук обязан промолчать и не ронять правку."""
    monkeypatch.setattr(apply_ruff_fixes, "find_ruff", lambda: None)
    assert apply_ruff_fixes.fix_paths([Path(__file__)]) == 0


def test_selected_rules_do_not_delete_code() -> None:
    """Набор правил неразрушающий: `F401` (удаление импорта) в него не входит."""
    selected = set(apply_ruff_fixes.SAFE_RULES.split(","))
    assert selected == {"I", "Q"}, "расширять набор можно только неразрушающими правилами"


def test_project_ruff_wins_over_global(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Окружение проекта важнее глобального: `which` вызывается только как запасной вариант."""
    executable = tmp_path / ".venv" / "bin" / "ruff"
    executable.parent.mkdir(parents=True)
    executable.touch()
    monkeypatch.setattr(hook_cli, "project_root", lambda: tmp_path)
    monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/ruff")
    assert apply_ruff_fixes.find_ruff() == str(executable)


@pytest.mark.skipif(apply_ruff_fixes.find_ruff() is None, reason="ruff не установлен")
def test_imports_are_sorted_and_code_kept(tmp_path: Path) -> None:
    """Сквозной прогон: импорты сортируются, кавычки правятся, ничего не удаляется."""
    target = tmp_path / "проба.py"
    target.write_text("import sys\nimport json\nimport os\n\nvalue = 'x'\n", encoding="utf-8")
    assert apply_ruff_fixes.fix_paths([target]) == 0
    assert target.read_text(encoding="utf-8") == (
        'import json\nimport os\nimport sys\n\nvalue = "x"\n'
    )


def test_broken_tool_call_is_silenced(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Сбой самого инструмента гасится: хук не срывает правку из-за чужой ошибки."""
    def explode(*_args: object, **_kwargs: object) -> None:
        raise OSError("ruff не запустился")

    target = tmp_path / "проба.py"
    target.write_text("x = 1\n", encoding="utf-8")
    monkeypatch.setattr(apply_ruff_fixes, "find_ruff", lambda: "/несуществующий/ruff")
    monkeypatch.setattr("subprocess.run", explode)
    assert apply_ruff_fixes.fix_paths([target]) == 0
