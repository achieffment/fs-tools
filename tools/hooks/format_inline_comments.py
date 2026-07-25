#!/usr/bin/env python3
"""Приводит inline-комментарии к нормальной форме: колонка либо два пробела.

Колоночные форматы (подблок — строки между пустыми строками, опора считается по
подблоку, поэтому правку соседней строки форматтер подхватывает сам):

- Markdown, только командные fenced-блоки (`bash`, `sh`, `shell`, `powershell`,
  `pwsh`, `bat`, `cmd`): опора — самая длинная строка подблока **среди всех**
  строк (в т.ч. без комментария, например соседняя команда) + 4;
- конфиги (`.toml`, `.yaml`, `.ini` и подобные — полный список в
  `CONFIG_SUFFIXES`): опора — самая длинная строка подблока **среди строк с
  комментарием** (несвязанная длинная строка вроде `default_rule = {...}` не
  должна утягивать далёкий одиночный комментарий) + 2.

Python — не колоночный формат: перед inline-комментарием ставится ровно два
пробела (PEP 8), в колонку комментарии не выравниваются. Комментарии ищутся
модулем `tokenize` (stdlib), а не регэкспом: `#` внутри строки или f-строки
комментарием не является.

Строка целиком-комментарий (`#` первым непробельным символом) не участвует и
подблок не разрывает. В конфигах `#` внутри строкового литерала
(`text = "# Заметки"`) — литерал, поэтому граница ищется с учётом кавычек, и
началом комментария считается только `#`, отделённый пробелом (иначе `a: b#c`
в YAML был бы разорван).

Скрипт не привязан к предметной области проекта: пакет `tools/hooks/` переносится
в другой репозиторий как есть. Обход файлов и режимы запуска (`--hook`,
`--check`, пути) — в общей обвязке `hook_cli`.
"""
from __future__ import annotations

import io
import re
import sys
import tokenize
from collections.abc import Callable
from dataclasses import dataclass

from tools.hooklib.hook_cli import main

_MARKDOWN_INLINE = re.compile(r"^(?P<base>.*\S)\s+#\s.*$")
_FENCE = re.compile(r"^\s*(?P<fence>`{3,}|~{3,})")
_COMMAND_LANGUAGES = frozenset({"bash", "sh", "shell", "powershell", "pwsh", "bat", "cmd"})

CONFIG_SUFFIXES = (".toml", ".yaml", ".yml", ".ini", ".cfg", ".conf", ".properties")
PYTHON_COMMENT_GAP = 2


@dataclass(frozen=True)
class AlignmentProfile:
    """Параметры колонки: отступ от опоры, порог применения, учёт строк без комментария."""

    pad: int
    min_rows: int
    include_plain: bool


MARKDOWN_PROFILE = AlignmentProfile(pad=4, min_rows=1, include_plain=True)
CONFIG_PROFILE = AlignmentProfile(pad=2, min_rows=1, include_plain=False)


class AlignmentGroup:
    """Копит строки одного подблока и на флаше выдаёт выровненные варианты."""

    def __init__(self, profile: AlignmentProfile) -> None:
        self._profile = profile
        self._rows: list[tuple[int, str, str]] = []
        self._base_len: list[int] = []

    def add_plain(self, base_len: int) -> None:
        """Строка без inline-комментария — участвует в опоре, если профиль это учитывает."""
        if self._profile.include_plain:
            self._base_len.append(base_len)

    def add_commented(self, index: int, base: str, comment: str) -> None:
        """Строка с inline-комментарием — участвует и в опоре, и в выравнивании."""
        self._base_len.append(len(base))
        self._rows.append((index, base, comment))

    def flush(self) -> dict[int, str]:
        """Возвращает выровненные строки подблока `{индекс: строка}` и сбрасывает состояние."""
        aligned: dict[int, str] = {}
        if len(self._rows) >= self._profile.min_rows:
            target = max(self._base_len) + self._profile.pad
            for index, base, comment in self._rows:
                aligned[index] = base + " " * (target - len(base)) + comment
        self._rows.clear()
        self._base_len.clear()
        return aligned


def _is_whole_line_comment(line: str) -> bool:
    return line.strip().startswith("#")


def _align_block(lines: list[str], offset: int, profile: AlignmentProfile,
                 comment_start: Callable[[str], int]) -> dict[int, str]:
    """Выравнивает подблоки внутри набора строк; ключи результата — индексы в `lines`."""
    group = AlignmentGroup(profile)
    aligned: dict[int, str] = {}
    for index, text in enumerate(lines, offset):
        stripped = text.rstrip()
        if not stripped:
            aligned.update(group.flush())
            continue
        if _is_whole_line_comment(stripped):
            continue
        position = comment_start(text)
        if position < 0:
            group.add_plain(len(stripped))
            continue
        group.add_commented(index, text[:position].rstrip(), text[position:])
    aligned.update(group.flush())
    return aligned


def _markdown_comment_start(line: str) -> int:
    """Индекс `#`, отделённого пробелами от текста строки, либо -1."""
    match = _MARKDOWN_INLINE.match(line)
    return line.index("#", len(match.group("base"))) if match is not None else -1


def _config_comment_start(line: str) -> int:
    """Индекс `#` вне строкового литерала и отделённого пробелом, либо -1."""
    quote: str | None = None
    index = 0
    while index < len(line):
        char = line[index]
        if quote is not None:
            if char == "\\" and quote == '"':
                index = index + 2
                continue
            if char == quote:
                quote = None
        elif char in ('"', "'"):
            quote = char
        elif char == "#" and (index == 0 or line[index - 1].isspace()):
            return index if line[:index].strip() else -1
        index = index + 1
    return -1


def _rebuild(text: str, aligned: dict[int, str]) -> str:
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines()
    for index, line in aligned.items():
        lines[index] = line
    rebuilt = newline.join(lines)
    return rebuilt + newline if text.endswith(("\n", "\r")) else rebuilt


def normalize_markdown(text: str) -> str:
    """Выравнивает комментарии внутри командных fenced-блоков, прочий текст не трогает."""
    lines = text.splitlines()
    aligned: dict[int, str] = {}
    inside_command_fence = False
    inside_fence = False
    block_start = 0
    for index, line in enumerate(lines):
        fence = _FENCE.match(line)
        if fence is None:
            continue
        if inside_fence:
            if inside_command_fence:
                aligned.update(
                    _align_block(lines[block_start:index], block_start,
                                 MARKDOWN_PROFILE, _markdown_comment_start)
                )
            inside_fence = False
            inside_command_fence = False
            continue
        inside_fence = True
        language = line.strip()[len(fence.group("fence")):].strip().lower()
        inside_command_fence = language in _COMMAND_LANGUAGES
        block_start = index + 1
    return _rebuild(text, aligned)


def normalize_config(text: str) -> str:
    """Выравнивает комментарии по всему файлу: подблоки разделены пустыми строками."""
    lines = text.splitlines()
    return _rebuild(text, _align_block(lines, 0, CONFIG_PROFILE, _config_comment_start))


def normalize_python(text: str) -> str:
    """Ставит ровно два пробела перед inline-комментарием; в колонку не выравнивает."""
    lines = text.splitlines()
    updated: dict[int, str] = {}
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return text  # незавершённый файл не трогаем
    for token in tokens:
        if token.type != tokenize.COMMENT:
            continue
        row, column = token.start
        line = lines[row - 1]
        base = line[:column].rstrip()
        if not base:
            continue  # комментарий занимает строку целиком
        updated[row - 1] = base + " " * PYTHON_COMMENT_GAP + line[column:]
    return _rebuild(text, updated)


NORMALIZERS = {
    ".md": normalize_markdown,
    ".py": normalize_python,
    **{suffix: normalize_config for suffix in CONFIG_SUFFIXES},
}


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], NORMALIZERS))
