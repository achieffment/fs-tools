"""Обработка круглых и квадратных скобок в имени."""
from __future__ import annotations

import re

from .base import Rule


class BracketsRule(Rule):
    """Круглые и квадратные скобки: с числом/датой убираем, с текстом сохраняем.

    Дубли файловых менеджеров ('Файл (1)', 'Файл [1]') -> 'file-01': скобки
    вокруг числа/даты снимаем, дальше DateRule/LeadingZero дополнят. Скобки с
    буквами ('(копия)', '[черновик]') оставляем как часть имени. Идёт после
    транслитерации (содержимое уже ASCII, проверка '[A-Za-z]' однозначна).
    Пустые и непарные/несовпадающие скобки ('Файл (1', 'инн (текст]') убираются:
    обрабатываем сбалансированные пары до стабилизации, остаток (непарные '()[]')
    вырезаем.
    """

    _BRACKET_PAIR = re.compile(r"\(([^()\[\]]*)\)|\[([^()\[\]]*)\]")
    _HAS_LETTER = re.compile(r"[A-Za-z]")
    _OPENERS = {"(": ")", "[": "]"}
    _CLOSERS = {")": "(", "]": "["}

    def apply(self, stem: str, is_dir: bool) -> str:
        prev = ""
        while prev != stem:  # вложенные пары: '((1))' -> '(1)' -> '1'
            prev = stem
            stem = self._BRACKET_PAIR.sub(self._replace, stem)
        return self._strip_unpaired(stem)

    @classmethod
    def _replace(cls, match: "re.Match[str]") -> str:
        content = match.group(1) if match.group(1) is not None else match.group(2)
        if cls._HAS_LETTER.search(content):
            return match.group(0)  # текст — скобки сохраняем
        return content  # число/дата/пусто — скобки убираем

    @classmethod
    def _strip_unpaired(cls, stem: str) -> str:
        # Стек сопоставляет открывающие с закрывающими; индексы найденных пар —
        # в pairs, всё остальное из '()[]' (непарное/несовпадающее) вырезаем.
        pairs: set[int] = set()
        stack: list[tuple[str, int]] = []
        for index, char in enumerate(stem):
            if char in cls._OPENERS:
                stack.append((char, index))
            elif char in cls._CLOSERS and stack and stack[-1][0] == cls._CLOSERS[char]:
                pairs.add(index)
                pairs.add(stack.pop()[1])
        return "".join(
            char
            for index, char in enumerate(stem)
            if index in pairs or (char not in cls._OPENERS and char not in cls._CLOSERS)
        )
