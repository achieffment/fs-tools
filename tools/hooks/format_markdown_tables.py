#!/usr/bin/env python3
"""Приводит GFM-таблицы Markdown к компактной нормальной форме.

Форма локальна: `| ячейка | ячейка |`, разделитель — `---` (с сохранением
маркеров выравнивания `:`). Ширина ячейки не зависит от остальных строк
таблицы, поэтому правка одной строки не требует перевыравнивания всей таблицы.

Скрипт не привязан к предметной области проекта: пакет `tools/hooks/` переносится
в другой репозиторий как есть. Обход файлов и режимы запуска (`--hook`,
`--check`, пути) — в общей обвязке `hook_cli`.
"""
from __future__ import annotations

import re
import sys

from tools.hooklib.hook_cli import main

_FENCE = re.compile(r"^\s*(?:`{3,}|~{3,})")
_SEPARATOR_CELL = re.compile(r"^:?-+:?$")
_ESCAPED_PIPE = "\x00"


def split_cells(line: str) -> list[str]:
    """Разбивает строку таблицы на ячейки; экранированный `\\|` не разделитель."""
    protected = line.strip().replace("\\|", _ESCAPED_PIPE)
    if protected.startswith("|"):
        protected = protected[1:]
    if protected.endswith("|"):
        protected = protected[:-1]
    return [cell.replace(_ESCAPED_PIPE, "\\|").strip() for cell in protected.split("|")]


def is_row(line: str) -> bool:
    """Сообщает, ограничена ли строка вертикальными чертами (строка таблицы)."""
    stripped = line.strip()
    return stripped.startswith("|") and stripped.endswith("|") and len(stripped) >= 2


def is_separator_row(line: str) -> bool:
    """Сообщает, является ли строка разделительной строкой GFM-таблицы."""
    if not is_row(line):
        return False
    cells = split_cells(line)
    return bool(cells) and all(_SEPARATOR_CELL.match(cell) for cell in cells)


def _format_separator_cell(cell: str) -> str:
    left = cell.startswith(":")
    right = cell.endswith(":") and cell != ":"
    return (":" if left else "") + "---" + (":" if right else "")


def _format_line(line: str, separator: bool, indent: str = "") -> str:
    cells = split_cells(line)
    if separator:
        return indent + "|" + "|".join(_format_separator_cell(cell) for cell in cells) + "|"
    return indent + "| " + " | ".join(cells) + " |"


def _indent_of(line: str) -> str:
    """Ведущие пробелы строки: таблица внутри списка не должна выпадать из пункта."""
    return line[:len(line) - len(line.lstrip())]


def normalize_text(text: str) -> str:
    """Возвращает текст, в котором все GFM-таблицы приведены к компактной форме."""
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines()
    result = list(lines)
    inside_fence = False
    index = 0
    while index < len(lines):
        if _FENCE.match(lines[index]):
            inside_fence = not inside_fence
            index = index + 1
            continue
        starts_table = (
            not inside_fence
            and is_row(lines[index])
            and index + 1 < len(lines)
            and is_separator_row(lines[index + 1])
        )
        if not starts_table:
            index = index + 1
            continue
        indent = _indent_of(lines[index])  # общий на всю таблицу
        result[index] = _format_line(lines[index], separator=False, indent=indent)
        result[index + 1] = _format_line(lines[index + 1], separator=True, indent=indent)
        end = index + 2
        while end < len(lines) and is_row(lines[end]):
            separator = is_separator_row(lines[end])
            result[end] = _format_line(lines[end], separator=separator, indent=indent)
            end = end + 1
        index = end
    formatted = newline.join(result)
    return formatted + newline if text.endswith(("\n", "\r")) else formatted


NORMALIZERS = {".md": normalize_text}


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], NORMALIZERS))
