"""Чтение и классификация правил из файла .fs-checker.

`.fs-checker` оформляется в стиле .gitignore, но с инвертированным смыслом: строки
описывают пути, которые ОБЯЗАНЫ существовать. Файл делится на два класса строк:

- положительные правила -> разбираются на префикс (якори) и последний сегмент
  (мандат); префикс разворачивает движок — `pathlib.Path.glob` или, для одного
  `**` в префиксе, собственный scandir-обход (см. engine.py);
- негативные правила (`!...`) -> собираются в единый ordered `pathspec.PathSpec`
  и применяются к относительным путям якорей/мандатов (с учётом порядка строк).
  В checker `!` всегда означает исключение из проверки; ведущие `!` схлопываются
  (`!!/a` эквивалентно `!/a`).

Свой код тут — только тривиальная оркестрация (пропуск комментариев/пустых строк,
снятие `!` и якорного `/`, разбиение на сегменты); gitignore-семантику самих
`!`-шаблонов целиком обеспечивает pathspec.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pathspec

from ..shared.pathspec_match import build_spec, path_text


class FsRuleError(Exception):
    """Файл .fs-checker отсутствует или не читается (некорректный запуск)."""


def _rstrip_rule(line: str) -> str:
    """Обрезает конечные пробелы, не экранированные обратным слэшем.

    Как в gitignore: значимый конечный пробел экранируется `\\ ` (нечётное число
    предшествующих `\\`); такой пробел сохраняется.
    """
    stripped = line
    while stripped.endswith(" "):
        head = stripped[:-1]
        trailing_backslashes = len(head) - len(head.rstrip("\\"))
        if trailing_backslashes % 2 == 1:
            break  # экранированный пробел — значимый
        stripped = head
    return stripped


def _normalize_negation(line: str) -> str:
    """Нормализует негатив: схлопывает ведущие `!` до одного отрицания.

    Возвращает паттерн БЕЗ ведущих `!` для передачи в pathspec. Таким образом
    `!!/a` и `!!!/a` трактуются как `!/a` (без re-include семантики).
    """
    return line.lstrip("!")


@dataclass(frozen=True)
class Rule:
    """Положительное правило: префикс (якори) + последний сегмент (мандат).

    `anchors` — сегменты, разворачиваемые `Path.glob` в существующие каталоги-якори;
    `require` — обязательный последний сегмент (проверяется литерально);
    `require_dir` — завершающий `/` в исходной строке: мандат проверяется как `is_dir()`,
    иначе как `exists()` (файл ИЛИ папка).
    """

    anchors: tuple[str, ...]
    require: str
    require_dir: bool
    pattern: str

    @classmethod
    def from_pattern(cls, pattern: str) -> Rule:
        """Разбирает строку правила. Завершающий `/` распознаётся ДО снятия якоря.

        Якорный и завершающий `/` снимаются для `glob`; `\\ ` разэкранируется в
        значимый пробел (нужно для литерального сравнения мандата без поддержки
        gitignore-экранирования у `Path.glob`).
        """
        require_dir = pattern.endswith("/")
        cleaned = pattern.strip("/").replace("\\ ", " ")
        segments = cleaned.split("/")
        *anchors, require = segments
        return cls(
            anchors=tuple(anchors),
            require=require,
            require_dir=require_dir,
            pattern=pattern,
        )


class Negation:
    """Негативы `.fs-checker`: единый ordered pathspec-канал.

    Шаблоны из строк `!...` (без ведущих `!`) компилируются в `pathspec.PathSpec`.
    Матч идёт по относительным путям якорей/мандатов. Порядок строк учитывается
    pathspec (`last-match-wins`), но в checker это влияет только на исключения:
    re-include через `!!...` не поддерживается (ведущие `!` схлопываются).
    """

    def __init__(self, spec: pathspec.PathSpec[Any]):
        self._spec = spec

    def is_pruned_path(self, rel_path: Path, is_dir: bool) -> bool:
        """Совпадает ли относительный путь якоря/мандата с негативом."""
        return self._spec.match_file(path_text(rel_path, is_dir))


@dataclass(frozen=True)
class FsRule:
    """Результат разбора .fs-checker: положительные правила + спека негативов."""

    rules: tuple[Rule, ...]
    negation: Negation


def load_fs_rule(root: Path, *, config_path: Path | None = None) -> FsRule:
    """Читает файл правил (`utf-8-sig` — BOM проглатывается).

    `config_path` задан (пришёл из `--config`) → читается именно этот файл с
    произвольным именем; иначе — `root/.fs-checker` (текущее поведение). Нет файла ->
    FsRuleError (некорректный запуск). Пропуск комментариев (ведущий `#`) и пустых
    строк делает сам этот разбор для ВСЕГО файла (до классификации) — в pathspec уходят
    `!`-шаблоны без ведущих `!`.
    """
    path = config_path if config_path is not None else root / ".fs-checker"
    if not path.is_file():
        raise FsRuleError(f"в выбранном каталоге нет файла .fs-checker: {path}")
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise FsRuleError(f"не удалось прочитать .fs-checker: {exc}") from exc

    rules: list[Rule] = []
    negatives: list[str] = []
    for line in text.splitlines():
        content = _rstrip_rule(line)
        if not content or content.startswith("#"):
            continue  # пустая строка или комментарий (только ведущий `#`)
        if content.startswith("!"):
            negated = _normalize_negation(content)
            if negated:
                negatives.append(negated)
            continue
        rule = Rule.from_pattern(content)
        if rule.require:  # отбрасываем вырожденные строки вроде "/" без сегментов
            rules.append(rule)

    spec = build_spec(negatives)
    return FsRule(rules=tuple(rules), negation=Negation(spec))
