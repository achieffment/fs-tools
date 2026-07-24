"""Обрезка не буквенно-цифровых символов по краям имени."""
from __future__ import annotations

import re

from .base import Rule


class TrimEdgeRule(Rule):
    """Обрезает не буквенно-цифровые символы по краям имени.

    '+' и '#' считаются символами имени (а не кромочным мусором) и сохраняются по
    обоим краям: это значимые символы в названиях вроде 'C#', 'C++', 'F#',
    'notepad++'. Иначе хвостовые '#'/'++' срезались бы, и 'C#'/'C++' схлопывались
    бы в 'C' (коллизия). Прочий не буквенно-цифровой мусор ('!', ',', '.', '@',
    '-') по-прежнему срезается. Барьеры безопасности не затрагиваются: '+'/'#' не
    разделители пути и не запрещены на Windows (см. safety.py).

    Исключение — парная скобка на краю: у 'inn-(...-net)' (или '[...]') концевую
    ')'/']' не срезаем, если есть непарная открывающая (симметрично для ведущей).
    Числовые скобки к этому моменту уже убраны BracketsRule.
    """

    _LEADING_JUNK = re.compile(r"^[^0-9A-Za-z+#]+")
    _TRAILING_JUNK = re.compile(r"[^0-9A-Za-z+#]+$")
    # Ведущие '_' сохраняем и у файлов, и у папок (например, _private,
    # __init__), обрезаем только остальной «мусор» по краям.
    _LEADING_UNDERSCORES = re.compile(r"^_+")
    _BRACKET_PAIRS = (("(", ")"), ("[", "]"))

    def apply(self, stem: str, is_dir: bool) -> str:
        leading = ""
        match = self._LEADING_UNDERSCORES.match(stem)
        if match:
            leading = match.group(0)
            stem = stem[len(leading):]
        stem = self._trim_leading(stem)
        stem = self._trim_trailing(stem)
        return leading + stem

    @classmethod
    def _trim_leading(cls, stem: str) -> str:
        match = cls._LEADING_JUNK.match(stem)
        if not match:
            return stem
        junk, tail = match.group(0), stem[match.end():]
        for opener, closer in cls._BRACKET_PAIRS:
            if opener in junk and tail.count(closer) > tail.count(opener):
                return opener + tail  # сохраняем парную ведущую скобку
        return tail

    @classmethod
    def _trim_trailing(cls, stem: str) -> str:
        match = cls._TRAILING_JUNK.search(stem)
        if not match:
            return stem
        head, junk = stem[:match.start()], match.group(0)
        for opener, closer in cls._BRACKET_PAIRS:
            if closer in junk and head.count(opener) > head.count(closer):
                return head + closer  # сохраняем парную концевую скобку
        return head
