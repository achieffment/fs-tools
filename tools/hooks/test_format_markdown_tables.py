"""Барьер для правок мимо хука: таблицы репозитория уже в компактной форме.

Тест лежит рядом со скриптом и переносится вместе с пакетом `tools/hooks/`,
подключённым к `pytest` через `testpaths` в `pyproject.toml`.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping

from tools.hooklib.hook_cli import Normalizer
from tools.hooks import format_markdown_tables


def test_repository_tables_are_normalized(
    unformatted_files: Callable[[Mapping[str, Normalizer]], list[str]],
) -> None:
    """Все таблицы репозитория совпадают с выводом форматтера (хук ничего бы не менял)."""
    errors = unformatted_files(format_markdown_tables.NORMALIZERS)
    assert not errors, (
        "Таблицы не в компактной форме: "
        + ", ".join(errors)
        + "; исправление: python3 -m tools.hooks.format_markdown_tables ."
    )


def test_columns_do_not_depend_on_other_rows() -> None:
    """Форма локальна: длинная ячейка в одной строке не меняет остальные строки."""
    source = "| a | b |\n|---|---|\n| очень длинное значение | 2 |\n| 1 | 2 |\n"
    assert format_markdown_tables.normalize_text(source) == source


def test_alignment_markers_are_preserved() -> None:
    """Маркеры выравнивания `:` — семантика GFM, а не косметика: сохраняются."""
    source = "|  a |  b  | c |\n|:--|--:|:-:|\n| 1 | 2 | 3 |\n"
    expected = "| a | b | c |\n|:---|---:|:---:|\n| 1 | 2 | 3 |\n"
    assert format_markdown_tables.normalize_text(source) == expected


def test_normalize_text_is_idempotent() -> None:
    """Повторная нормализация ничего не меняет — хук не зациклится на своих же правках."""
    once = format_markdown_tables.normalize_text("| a | b |\n|:-|-:|\n| 1 | 2 |\n")
    assert format_markdown_tables.normalize_text(once) == once


def test_fenced_blocks_are_untouched() -> None:
    """Строки с `|` внутри fenced-блока — пример, а не таблица; форматтер их не трогает."""
    source = "```text\n|  не | таблица  |\n|-----|----------|\n```\n"
    assert format_markdown_tables.normalize_text(source) == source


def test_indented_table_keeps_its_nesting() -> None:
    """Таблица внутри пункта списка сохраняет отступ — иначе выпадет из пункта."""
    source = "- пункт:\n\n  | a  | b |\n  |--|--|\n  | 1 | 2 |\n"
    expected = "- пункт:\n\n  | a | b |\n  |---|---|\n  | 1 | 2 |\n"
    assert format_markdown_tables.normalize_text(source) == expected


def test_quoted_lines_are_not_tables() -> None:
    """Строка цитаты начинается с `>`, а не с `|` — форматтер в неё не лезет."""
    source = "> | a | b |\n> |--|--|\n"
    assert format_markdown_tables.normalize_text(source) == source
