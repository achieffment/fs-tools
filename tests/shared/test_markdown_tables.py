"""Проверяет выравнивание столбцов GFM-таблиц в Markdown."""
from __future__ import annotations

import re
from pathlib import Path

_SEP_CELL = re.compile(r"^:?-+:?$")


def _iter_markdown_files(root: Path) -> list[Path]:
    files = sorted(root.rglob("*.md")) + sorted(root.rglob("*.mdc"))
    return [path for path in files if ".venv" not in path.parts and ".scratch" not in path.parts]


def _split_cells(line: str) -> list[str]:
    stripped = line.strip()
    protected = stripped.replace("\\|", "\x00")
    if protected.startswith("|"):
        protected = protected[1:]
    if protected.endswith("|"):
        protected = protected[:-1]
    return [cell.replace("\x00", "\\|").strip() for cell in protected.split("|")]


def _is_row(line: str) -> bool:
    stripped = line.strip()
    return stripped.startswith("|") and stripped.endswith("|") and len(stripped) >= 2


def _is_separator_row(line: str) -> bool:
    cells = _split_cells(line)
    return bool(cells) and all(_SEP_CELL.match(cell) for cell in cells)


def _find_tables(lines: list[str]) -> list[tuple[int, int]]:
    tables = []
    index = 0
    while index < len(lines) - 1:
        if _is_row(lines[index]) and _is_separator_row(lines[index + 1]):
            start = index
            end = index + 2
            while end < len(lines) and _is_row(lines[end]):
                end = end + 1
            tables.append((start, end))
            index = end
        else:
            index = index + 1
    return tables


def _table_errors(path: Path) -> list[str]:
    lines = path.read_text(encoding="utf-8").splitlines()
    errors: list[str] = []
    for start, end in _find_tables(lines):
        block = lines[start:end]
        rows = [_split_cells(line) for line in block]
        column_count = len(rows[0])
        if any(len(row) != column_count for row in rows):
            continue
        widths = [0] * column_count
        for row_index, row in enumerate(rows):
            if row_index == 1:
                continue
            for column_index, cell in enumerate(row):
                widths[column_index] = max(widths[column_index], len(cell))
        widths = [max(width, 3) for width in widths]

        for row_index, (line, row) in enumerate(zip(block, rows)):
            if row_index == 1:
                expected = "|" + "|".join("-" * (width + 2) for width in widths) + "|"
            else:
                cells = [
                    row[column_index].ljust(widths[column_index])
                    for column_index in range(column_count)
                ]
                expected = "| " + " | ".join(cells) + " |"
            if line != expected:
                errors.append(
                    f"{path}:L{start + row_index + 1}: expected {expected!r}, got {line!r}"
                )
    return errors


def test_markdown_table_alignment() -> None:
    """Столбцы таблиц выровнены по ширине самой длинной ячейки столбца."""
    root = Path(__file__).resolve().parents[2]
    errors: list[str] = []
    for path in _iter_markdown_files(root):
        errors.extend(_table_errors(path))
    assert not errors, "\n".join(errors)
