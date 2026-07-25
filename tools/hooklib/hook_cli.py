"""Общая обвязка хук-скриптов форматирования: обход файлов и режимы запуска.

Скрипт-форматтер задаёт только функции нормализации текста по расширениям и
передаёт их в `main` — обход, запись, разбор события `PostToolUse` и коды
возврата общие. Модуль самодостаточен (только stdlib) и переносится вместе с
пакетом `tools/`.
"""
from __future__ import annotations

import json
import sys
from collections.abc import Callable, Collection, Iterator, Mapping
from pathlib import Path
from typing import TextIO

SKIP_DIRECTORIES = frozenset({
    ".git", ".venv", "venv", "node_modules", "__pycache__", ".scratch",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox", ".eggs",
    "build", "dist",  # артефакты сборки: копии исходников
})

Normalizer = Callable[[str], str]


_ROOT_MARKERS = (".git", "pyproject.toml")


def project_root() -> Path:
    """Корень репозитория: ближайший вверх каталог с маркером `.git`/`pyproject.toml`.

    Поиск по маркеру, а не фиксированный `parents[N]`: глубина вложенности
    модуля — деталь раскладки, от которой корень зависеть не должен.
    """
    current = Path(__file__).resolve()
    for parent in current.parents:
        if any((parent / marker).exists() for marker in _ROOT_MARKERS):
            return parent
    return current.parents[-1]


def iter_paths(target: Path, suffixes: Collection[str]) -> Iterator[Path]:
    """Отдаёт файлы с указанными расширениями: сам файл либо каталог без служебных папок."""
    if target.is_file():
        if target.suffix.lower() in suffixes:
            yield target
        return
    for path in sorted(target.rglob("*")):
        if path.is_file() and path.suffix.lower() in suffixes:
            if not SKIP_DIRECTORIES.intersection(path.parts):
                yield path


def iter_files(target: Path, suffixes: Mapping[str, Normalizer]) -> Iterator[Path]:
    """Отдаёт файлы, для расширений которых объявлен нормализатор."""
    return iter_paths(target, suffixes.keys())


def format_file(path: Path, normalize: Normalizer, write: bool) -> bool:
    """Форматирует файл; True — содержимое расходилось с нормальной формой.

    Файл, который не читается как UTF-8 (чужая кодировка, бинарь с текстовым
    расширением), пропускается: форматтер не должен ни падать, ни портить его.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False
    formatted = normalize(text)
    if formatted == text:
        return False
    if write:
        try:
            path.write_text(formatted, encoding="utf-8")
        except OSError:
            return False
    return True


def event_paths(stream: TextIO) -> list[Path]:
    """Пути из события `PostToolUse` (JSON на stdin); при любой ошибке — пустой список."""
    try:
        payload = json.loads(stream.read())
    except (json.JSONDecodeError, OSError, ValueError):
        return []
    if not isinstance(payload, dict):
        return []
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return []
    values = [tool_input.get(key) for key in ("file_path", "notebook_path")]
    return [Path(value) for value in values if isinstance(value, str) and value]


def _run_hook(suffixes: Mapping[str, Normalizer]) -> int:
    """Форматирует файл из события `PostToolUse`; любая ошибка гасится кодом 0.

    Перехват намеренно широкий: хук не должен срывать правку пользователя из-за
    собственного дефекта. В режимах `--check` и списка путей исключения не
    гасятся — там сбой нужен видимым.
    """
    for path in event_paths(sys.stdin):
        normalize = suffixes.get(path.suffix.lower())
        if normalize is None or not path.is_file():
            continue
        try:
            format_file(path, normalize, write=True)
        except Exception:  # pylint: disable=broad-exception-caught
            return 0
    return 0


def main(argv: list[str], suffixes: Mapping[str, Normalizer]) -> int:
    """Точка входа: `--hook` (событие из stdin), `--check` (только проверка) или пути."""
    if argv and argv[0] == "--hook":
        return _run_hook(suffixes)
    check = bool(argv) and argv[0] == "--check"
    targets = argv[1:] if check else argv
    if not targets:
        targets = ["."]
    changed: list[Path] = []
    for target in targets:
        for path in iter_files(Path(target), suffixes):
            if format_file(path, suffixes[path.suffix.lower()], write=not check):
                changed.append(path)
    for path in changed:
        print(f"{path}: {'не в нормальной форме' if check else 'переформатирован'}")
    return 1 if check and changed else 0
