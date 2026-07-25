#!/usr/bin/env python3
"""Прогоняет неразрушающие автоправки `ruff` по изменённому Python-файлу.

Порядок импортов и стиль кавычек — работа стандартного линтера, а не правил в
`.claude/rules/`: агенту не нужно помнить порядок групп PEP 8, если `ruff`
расставит их сам.

Набор правил сознательно сужен до `I` (isort) и `Q` (кавычки) — обе категории
только переставляют и переписывают, ничего не удаляя. Полный автофикс по
конфигурации проекта опасен внутри сессии: правка обычно идёт в два шага —
сначала импорт, потом код, который его использует, — и `F401` успел бы удалить
импорт между ними.

`ruff` ищется в виртуальном окружении проекта, затем в `PATH`; если его нет —
скрипт молча выходит с кодом `0`, поэтому хук безопасен в проекте без `ruff`.

Режимы запуска:
    --hook              событие PostToolUse из stdin (JSON), правится файл из `tool_input`;
    <путь> ...          правит указанные файлы и каталоги.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from tools.hooklib import hook_cli

_VENV_CANDIDATES = (
    Path(".venv") / "bin" / "ruff",
    Path(".venv") / "Scripts" / "ruff.exe",
    Path("venv") / "bin" / "ruff",
)
_TIMEOUT_SECONDS = 30
SAFE_RULES = "I,Q"  # сортировка импортов и кавычки: ничего не удаляют


def find_ruff() -> str | None:
    """Путь к `ruff`: окружение проекта важнее глобального, `None` — инструмента нет."""
    root = hook_cli.project_root()
    for candidate in _VENV_CANDIDATES:
        executable = root / candidate
        if executable.exists():
            return str(executable)
    return shutil.which("ruff")


def fix_paths(paths: list[Path]) -> int:
    """Запускает `ruff check --fix` по путям; ошибки инструмента не считаются сбоем хука."""
    targets = [str(path) for path in paths if path.exists()]
    if not targets:
        return 0
    executable = find_ruff()
    if executable is None:
        return 0
    try:
        subprocess.run(
            [executable, "check", "--fix", "--quiet", "--select", SAFE_RULES, *targets],
            check=False,
            capture_output=True,
            timeout=_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.SubprocessError):
        return 0
    return 0


def main(argv: list[str]) -> int:
    """Точка входа: событие `PostToolUse` из stdin либо явные пути."""
    if argv and argv[0] == "--hook":
        paths = [path for path in hook_cli.event_paths(sys.stdin) if path.suffix == ".py"]
        return fix_paths(paths)
    targets = argv or ["."]
    paths = [path for target in targets for path in hook_cli.iter_paths(Path(target), {".py"})]
    return fix_paths(paths)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
