"""Распознавание дат и приведение их к ISO-форме."""
from __future__ import annotations

import re
from datetime import datetime

from .base import Rule


class DateRule(Rule):
    """
    Находит даты в имени и приводит их к ISO-форме с плейсхолдерами '00'.
    Порядок альтернатив важен: от самого специфичного к общему, чтобы
    частичные шаблоны не «съедали» более полные. Уже нормализованные формы
    распознаются первыми и не меняются (идемпотентность).
    """

    # Внешние границы исключают соседние буквы И цифры: дата — отдельный токен,
    # ограниченный разделителями (. - _ / пробел) или краями строки. Иначе цифры
    # внутри слов давали бы ложные даты: model2020, version2021, abc1999x.
    #
    # ВАЖНО: '_' — собственный токен-разделитель нормализатора (он сам ставит его
    # между токенами: 'dump_2020-...', 'name_2020'). В двухполевой 'mmyy' '_' НЕ
    # считается разделителем: иначе ведущий ноль индекса рядом с годом ('5 ' ->
    # LeadingZero -> '05_2020-...') на повторном прогоне читался бы как MM_YYYY и
    # ломал уже валидную дату (05_2020-05-20 -> 2020-05-00_05-20). Это коллизия с
    # очень частым 'index_year'/'name_year'. В трёхполевой 'full' '_' оставлен:
    # 'YYYY_MM_DD' однозначна и не конфликтует, так что 2020_05_20 -> 2020-05-20.
    _DATE_TOKEN = re.compile(
        r"""
        (?<![0-9A-Za-z])                # слева не буква/цифра
        (?:
            (?P<norm>                   # уже готовый ISO — не трогаем (идемпотентность)
                \d{4,4}-\d{2,2}-\d{2,2}
            )
          | (?P<full>                   # полная дата: YYYY.MM.DD или DD.MM.YYYY
                \d{4,4}[._/-]\d{1,2}[._/-]\d{1,2}
              | \d{1,2}[._/-]\d{1,2}[._/-]\d{4,4}
            )
          | (?P<mmyy>                   # месяц+год: MM.YYYY или YYYY.MM
                \d{1,2}[./-]\d{4,4}     # '_' НЕ разделитель здесь (см. выше)
              | \d{4,4}[./-]\d{1,2}
            )
          | (?P<year>                   # только год
                \d{4,4}
            )
        )
        (?![0-9A-Za-z])                 # справа не буква/цифра
        """,
        re.VERBOSE,
    )
    # Делит найденную дату на части. Должен покрывать все разделители групп выше,
    # включая '_' (его допускает трёхполевая 'full': 2020_05_20). Не убирай '_'
    # «для симметрии» с 'mmyy' — сломается разбор подчёркнутой полной даты.
    _SEPARATOR = re.compile(r"[._/\-]")

    # Каноническая дата (после нормализации) и её соседние разделители.
    # Используется, чтобы любой разделитель вокруг даты привести к '_'
    # (2020-05-05-file -> 2020-05-05_file, dump-2020-05-05 -> dump_2020-05-05).
    _ISO_DATE = r"\d{4,4}-\d{2,2}-\d{2,2}"
    _BORDERED_DATE = re.compile(
        r"(?P<pre>[ ._/\-]+)?(?P<date>" + _ISO_DATE + r")(?P<post>[ ._/\-]+)?"
    )

    def apply(self, stem: str, is_dir: bool) -> str:
        stem = self._DATE_TOKEN.sub(self._replace, stem)
        return self._BORDERED_DATE.sub(self._normalize_border, stem)

    @classmethod
    def _replace(cls, match: "re.Match[str]") -> str:
        if match.group("norm"):
            return match.group(0)
        if match.group("full"):
            return cls._format_full(match.group("full")) or match.group(0)
        if match.group("mmyy"):
            return cls._format_mmyy(match.group("mmyy")) or match.group(0)
        if match.group("year"):
            year = int(match.group("year"))
            if 1900 <= year <= 2099:
                return f"{year:04d}-00-00"
            return match.group(0)
        return match.group(0)

    @staticmethod
    def _normalize_border(match: "re.Match[str]") -> str:
        result = match.group("date")
        if match.group("pre") is not None:
            result = "_" + result
        if match.group("post") is not None:
            result = result + "_"
        return result

    @classmethod
    def _format_full(cls, text: str) -> str | None:
        parts = cls._SEPARATOR.split(text)
        if len(parts[0]) == 4:
            year, month, day = parts  # ISO-порядок
        else:
            day, month, year = parts  # день-первым
        try:
            date = datetime(int(year), int(month), int(day))
        except ValueError:
            return None
        return f"{date.year:04d}-{date.month:02d}-{date.day:02d}"

    @classmethod
    def _format_mmyy(cls, text: str) -> str | None:
        parts = cls._SEPARATOR.split(text)
        if len(parts[0]) == 4:
            year, month = parts
        else:
            month, year = parts
        month_number = int(month)
        if not 1 <= month_number <= 12:
            return None
        return f"{int(year):04d}-{month_number:02d}-00"
