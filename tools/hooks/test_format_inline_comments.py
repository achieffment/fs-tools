"""Барьер для правок мимо хука: комментарии репозитория уже выровнены.

Тест лежит рядом со скриптом и переносится вместе с пакетом `tools/hooks/`.
Профили Markdown и TOML различаются намеренно — их отличия зафиксированы
отдельными проверками ниже.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping

from tools.hooklib.hook_cli import Normalizer
from tools.hooks import format_inline_comments


def test_repository_comments_are_aligned(
    unformatted_files: Callable[[Mapping[str, Normalizer]], list[str]],
) -> None:
    """Все `*.md` и `*.toml` репозитория совпадают с выводом форматтера."""
    errors = unformatted_files(format_inline_comments.NORMALIZERS)
    assert not errors, (
        "Комментарии не выровнены: "
        + ", ".join(errors)
        + "; исправление: python3 -m tools.hooks.format_inline_comments ."
    )


def test_markdown_column_counts_lines_without_comments() -> None:
    """Markdown-профиль: опора — самая длинная строка подблока, даже без комментария."""
    source = (
        "```bash\nls  # список\nочень длинная команда без комментария\ncd /tmp  # переход\n```\n"
    )
    expected = (
        "```bash\n"
        "ls                                       # список\n"
        "очень длинная команда без комментария\n"
        "cd /tmp                                  # переход\n"
        "```\n"
    )
    assert format_inline_comments.normalize_markdown(source) == expected


def test_markdown_single_comment_is_aligned_too() -> None:
    """Одиночный комментарий тоже встаёт в колонку: `min_rows=1`, опора — длиннейшая строка."""
    source = "```bash\npytest -q  # тесты\nruff check .\n```\n"
    expected = "```bash\npytest -q       # тесты\nruff check .\n```\n"
    assert format_inline_comments.normalize_markdown(source) == expected


def test_markdown_ignores_non_command_fences() -> None:
    """Выравниваются только командные fenced-блоки; `text`-блок — пример, а не команды."""
    source = "```text\na  # раз\nbbbb  # два\n```\n"
    assert format_inline_comments.normalize_markdown(source) == source


def test_markdown_handles_tilde_fences() -> None:
    """Блок на тильдах — тот же fenced-блок GFM, что и на обратных кавычках."""
    source = "~~~bash\nls  # раз\ncd /tmp  # два\n~~~\n"
    expected = "~~~bash\nls         # раз\ncd /tmp    # два\n~~~\n"
    assert format_inline_comments.normalize_markdown(source) == expected


def test_markdown_hash_inside_quotes_is_not_the_comment() -> None:
    """Колонка считается по последнему `#`, отделённому пробелами: `'#'` внутри команды — данные."""
    source = "```bash\ngrep '#' file  # ищем решётку\nls  # список\n```\n"
    expected = "```bash\ngrep '#' file    # ищем решётку\nls               # список\n```\n"
    assert format_inline_comments.normalize_markdown(source) == expected


def test_config_single_comment_gets_two_spaces() -> None:
    """Конфиг-профиль: одиночный комментарий выравнивается уже при одной строке (`pad=2`)."""
    assert format_inline_comments.normalize_config("a = 1     # раз\n") == "a = 1  # раз\n"


def test_config_column_ignores_lines_without_comments() -> None:
    """Конфиг-профиль: длинная строка без комментария не утягивает колонку."""
    source = "value = 1  # одиночный\nother = { a = 1, b = 2, c = 3, d = 4 }\n"
    assert format_inline_comments.normalize_config(source) == source


def test_config_hash_inside_string_is_not_a_comment() -> None:
    """`#` внутри строкового литерала — часть значения, а не начало комментария."""
    source = 'text = "# Заметки"\n'
    assert format_inline_comments.normalize_config(source) == source


def test_config_escaped_quote_does_not_end_the_string() -> None:
    """Экранированная кавычка внутри значения не закрывает литерал — `#` там остаётся данными."""
    source = 'text = "цитата \\" и # решётка"   # настоящий комментарий\n'
    expected = 'text = "цитата \\" и # решётка"  # настоящий комментарий\n'
    assert format_inline_comments.normalize_config(source) == expected


def test_config_hash_without_leading_space_is_value() -> None:
    """`#`, приклеенный к значению (`a: b#c` в YAML), — часть значения, а не комментарий."""
    source = "url: http://host/path#anchor\n"
    assert format_inline_comments.normalize_config(source) == source


def test_config_suffixes_cover_yaml_family() -> None:
    """Конфиг-профиль объявлен для всех родственных TOML форматов, а не только `.toml`."""
    assert {".toml", ".yaml", ".yml", ".ini", ".cfg", ".conf"} <= set(
        format_inline_comments.NORMALIZERS
    )


def test_blank_line_starts_a_new_block() -> None:
    """Подблоки независимы: пустая строка сбрасывает опорную колонку."""
    source = "a = 1  # раз\n\nbbbbbbbb = 2  # два\n"
    assert format_inline_comments.normalize_config(source) == source


def test_python_gets_exactly_two_spaces() -> None:
    """Python — не колоночный формат: ровно два пробела, без выравнивания соседних строк."""
    source = "x = 1        # раз\nlonger_name = 2  # два\n"
    expected = "x = 1  # раз\nlonger_name = 2  # два\n"
    assert format_inline_comments.normalize_python(source) == expected


def test_python_whole_line_comment_keeps_indent() -> None:
    """Комментарий на своей строке — не inline: отступ кода сохраняется."""
    source = "if value:\n    # пояснение\n    call()\n"
    assert format_inline_comments.normalize_python(source) == source


def test_python_hash_inside_string_is_untouched() -> None:
    """`#` внутри строки (в т.ч. комментарий verbose-регэкспа) — не комментарий Python."""
    source = 'PATTERN = re.compile(\n    r"""\n    \\d+          # цифры\n    """\n)\n'
    assert format_inline_comments.normalize_python(source) == source


def test_python_broken_syntax_is_left_alone() -> None:
    """Незавершённый файл `tokenize` разобрать не может — правка не применяется."""
    source = "def broken(  # хвост\n"
    assert format_inline_comments.normalize_python(source) == source


def test_normalizers_are_idempotent() -> None:
    """Повторная нормализация ничего не меняет — хук не зациклится на своих же правках."""
    for normalize, source in [
        (format_inline_comments.normalize_markdown, "```bash\nls  # раз\ncd /tmp  # два\n```\n"),
        (format_inline_comments.normalize_config, "a = 1   # раз\nbb = 2  # два\n"),
        (format_inline_comments.normalize_python, "x = 1      # раз\ny = 2  # два\n"),
    ]:
        once = normalize(source)
        assert normalize(once) == once
