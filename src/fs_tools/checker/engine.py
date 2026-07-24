"""Разворачивание префиксов правил по ФС и сбор отсутствующих путей.

Модель: префикс правила = множество УЖЕ существующих каталогов-якорей, последний
сегмент = обязательный мандат. Префиксы без `**` (или с несколькими `**`)
разворачивает `Path.glob`; префикс с ровно одним `**` разворачивается собственным
scandir-обходом (`_expand_anchors_recursive`, не разыменовывает symlink) — быстрее
на больших деревьях. Обе стратегии дают одинаковый итоговый набор якорей: скрытые
каталоги `Path.glob` тоже находит, но `_check_group` отбрасывает их через
`_is_hidden` до проверки мандата. Нарушение — отсутствие мандата в найденном
якоре. Если префикс не дал якорей (литерал отсутствует, `*`/`**` ничего не
нашли) — это не нарушение. Но если `**`-обход не смог просканировать каталог
(`OSError`: нет прав, гонка удаления) — это техническая ошибка, а не «нет
совпадений»: фиксируется отдельно в `CheckResult.errors`, не смешивается с
`missing` и не проглатывается молча.

Негативы (`!`) применяются единым ordered pathspec-каналом к относительным путям
якорей и мандатов (`anchor/require`). В checker это всегда исключение из проверки:
если совпало — кандидат пропускается.
"""
from __future__ import annotations

import fnmatch
import os
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from .rule import FsRule, Rule


@dataclass
class CheckResult:
    """Итог проверки: отсортированные отсутствующие пути, ошибки чтения и счётчики.

    `errors` — каталоги, которые не удалось просканировать (`OSError`: нет прав,
    гонка удаления и т.п.) при разворачивании префиксов с `**`. Такой сбой —
    техническая ошибка, а не «якорь не найден» (последнее — штатный, не-нарушающий
    случай по документированной семантике `.fs-checker`), поэтому не смешивается с
    `missing` и не проглатывается молча.
    """

    missing: list[str]
    rules_checked: int
    anchors_found: int
    errors: list[str]


@dataclass
class _ScanState:
    """Мутируемое состояние одного прогона `check()`: кэш якорей + сырые ошибки сканирования.

    `errors` хранит пары (абсолютный путь, текст исключения) — релятивизация к `root`
    откладывается до `check()`, чтобы не тащить `root` через весь рекурсивный обход
    только ради форматирования сообщения об ошибке (лишний параметр в горячем пути).
    """

    cache: dict[tuple[str, ...], tuple[Path, ...]]
    errors: set[tuple[Path, str]]


def _is_hidden(rel: Path) -> bool:
    """Скрытый ли путь: любая компонента начинается с `.` (такие не обходим)."""
    return any(part.startswith(".") for part in rel.parts)


class FsChecker:
    """Проверка структуры по правилам `.fs-checker` (read-only)."""

    def __init__(self, fs_rule: FsRule):
        self._rules = fs_rule.rules
        self._negation = fs_rule.negation

    def check(self, root: Path) -> CheckResult:
        """Разворачивает все правила от `root`, собирает отсутствующие пути (дедуп+сорт)."""
        missing: set[str] = set()
        state = _ScanState(cache={}, errors=set())
        anchors = 0
        groups = self._group_rules_by_anchors()
        for anchor_key, rules in groups.items():
            anchors = anchors + self._check_group(root, anchor_key, rules, missing, state)
        errors = sorted(
            f"{path.relative_to(root).as_posix()}: {message}" for path, message in state.errors
        )
        return CheckResult(
            missing=sorted(missing),
            rules_checked=len(self._rules),
            anchors_found=anchors,
            errors=errors,
        )

    def _group_rules_by_anchors(self) -> dict[tuple[str, ...], tuple[Rule, ...]]:
        """Группирует правила по префиксу якорей, чтобы не разворачивать его повторно."""
        grouped: dict[tuple[str, ...], list[Rule]] = {}
        for rule in self._rules:
            key = rule.anchors
            rules = grouped.get(key)
            if rules is None:
                grouped[key] = [rule]
                continue
            rules.append(rule)
        return {key: tuple(rules) for key, rules in grouped.items()}

    def _expand_anchors(
        self,
        root: Path,
        anchor_key: tuple[str, ...],
        state: _ScanState,
    ) -> tuple[Path, ...]:
        """Разворачивает каталог-якоря один раз на группу правил (с кэшем по префиксу)."""
        cached = state.cache.get(anchor_key)
        if cached is not None:
            return cached
        # Пустой префикс (правило из одного сегмента) => единственный якорь — сам root.
        # root.glob(".") НЕДОПУСТИМ (ValueError на Python 3.13+/3.14), поэтому особый случай.
        anchors: Iterable[Path]
        if not anchor_key:
            anchors = [root]
        elif "**" in anchor_key and anchor_key.count("**") == 1:
            anchors = self._expand_anchors_recursive(root, anchor_key, state.errors)
        else:
            anchors = root.glob("/".join(anchor_key))
        expanded = tuple(anchors)
        state.cache[anchor_key] = expanded
        return expanded

    def _expand_anchors_recursive(
        self,
        root: Path,
        anchor_key: tuple[str, ...],
        errors: set[tuple[Path, str]],
    ) -> tuple[Path, ...]:
        """Разворачивает префикс с `**` через scandir (быстрее на больших деревьях)."""
        found: list[Path] = []
        self._walk_recursive(root, anchor_key, 0, found, errors)
        return tuple(found)

    def _walk_recursive(
        self,
        current: Path,
        anchor_key: tuple[str, ...],
        index: int,
        found: list[Path],
        errors: set[tuple[Path, str]],
    ) -> None:
        """Рекурсивно сопоставляет сегменты anchors с каталогами на диске."""
        if index >= len(anchor_key):
            found.append(current)
            return
        segment = anchor_key[index]
        if segment == "**":
            self._walk_recursive(current, anchor_key, index + 1, found, errors)
            for child in self._iter_child_dirs(current, errors):
                self._walk_recursive(child, anchor_key, index, found, errors)
            return
        for child in self._iter_child_dirs(current, errors):
            if fnmatch.fnmatch(child.name, segment):
                self._walk_recursive(child, anchor_key, index + 1, found, errors)

    def _iter_child_dirs(self, current: Path, errors: set[tuple[Path, str]]) -> tuple[Path, ...]:
        """Дочерние каталоги (без скрытых, без разыменования symlink).

        `OSError` (нет прав, гонка удаления) — не «нет совпадений», а сбой сканирования:
        фиксируется в `errors` (абсолютный путь + текст исключения), а не проглатывается
        вместе со штатным пустым случаем.
        """
        directories: list[Path] = []
        try:
            with os.scandir(current) as entries:
                for entry in entries:
                    name = entry.name
                    if name.startswith("."):
                        continue
                    if not entry.is_dir(follow_symlinks=False):
                        continue
                    directories.append(Path(entry.path))
        except OSError as exc:
            errors.add((current, str(exc)))
            return ()
        return tuple(directories)

    def _check_group(
        self,
        root: Path,
        anchor_key: tuple[str, ...],
        rules: tuple[Rule, ...],
        missing: set[str],
        state: _ScanState,
    ) -> int:
        """Проверяет группу правил с одинаковым префиксом. Возвращает число якорей-кандидатов."""
        anchors = self._expand_anchors(root, anchor_key, state)
        anchor_count = 0
        for anchor_dir in anchors:
            if not anchor_dir.is_dir():
                continue
            rel = anchor_dir.relative_to(root)
            if rel.parts and _is_hidden(rel):
                continue
            if self._negation.is_pruned_path(rel, is_dir=True):
                continue
            for rule in rules:
                target_rel = rel / rule.require
                if self._negation.is_pruned_path(target_rel, is_dir=False):
                    continue
                if self._negation.is_pruned_path(target_rel, is_dir=True):
                    continue
                anchor_count = anchor_count + 1
                target = anchor_dir / rule.require
                result = target.is_dir() if rule.require_dir else target.exists()
                if not result:
                    missing.add(target_rel.as_posix())
        return anchor_count
