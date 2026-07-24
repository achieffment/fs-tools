"""Read-only обход дерева и сбор нарушений структуры/контента базы знаний.

Классификация узла: каталог — «групповой», если его basename совпадает с именем
одной из групп конфига (регистрозависимо, на любой глубине); иначе — «тематический».
Групповые узлы проверяются по F1/F4 (обязательный файл), F7/F9–F13 (опциональный
файл с контент-правилом), F2/F3/F5/F6/F8 (контент строки `line`: ожидание
`prefix` + база + `suffix`, где база — литерал `text` при `mode="text"` либо имя
папки-предка при `mode="folder"` на `level` уровней вверх; сравнение —
`equals`/`contains` по `type`) и
F14 (не должна существовать пустой — рекурсивно, в т.ч. вложенные
подпапки). Тематические узлы проверяются по F15 (файлы напрямую в узле запрещены;
сам `.fs-schemer.toml` под неё не попадает — он скрытый и отсеян общим фильтром). F15
выключается глобально `[defaults].check_loose_files = false` (`config.py`): тогда
файлы вне групп игнорируются, проверяются только объявленные группы.
`group.file`/`default_rule` применяются только к файлам, лежащим НЕПОСРЕДСТВЕННО в
групповой папке (не рекурсивно) — рекурсивный обход зарезервирован только для F14.
`group.file` и `default_rule` **накладываются**: файл с записью `[[group.file]]`
дополнительно проверяется по `default_rule` группы, если проходит её фильтр
расширений (кроме `exclude_prefix`-файлов, которые `default_rule` не трогает
никогда). Несколько записей `[[group.file]]` с одинаковым `name` — валидны и
комбинируются: каждая выполняет свою content-проверку независимо, а обязательность
файла определяется по «строже побеждает» (файл обязателен, если хотя бы одна из
его записей не `optional`). `files_checked` считает выполненные content-проверки,
а не уникальные файлы — файл, задетый и `group.file`, и `default_rule` (или
несколькими записями `group.file`), увеличивает счётчик на каждую проверку.
По умолчанию (`strict=False`) обход не спускается в подпапки группы вовсе: их
содержимое не классифицируется ни группой, ни тематическим узлом, F15 на них не
срабатывает — вложенность внутри группы разрешена. `strict=True` включает прежнее
поведение: подпапки группы заново классифицируются наравне с остальным деревом.
`default_rule.extensions`/`exclude_extensions` (см. `config.py`) сужают круг файлов,
которые вообще читаются под `default_rule` — не подошедшие под фильтр не читаются
и не попадают в `files_checked` (не нарушение).

Обход — `os.walk` от корня без `followlinks` (симлинки не разыменовываются); скрытые
(на `.`) каталоги и файлы пропускаются — как у normalizer/checker.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from .config import ContentRule, Group, GroupFile, SchemeConfig, SchemeConfigError


@dataclass(frozen=True)
class Violation:
    """Одно нарушение: тип, относительный путь и (для контентных) ожидание/факт."""

    path: str
    kind: str
    expected: str = ""
    actual: str = ""


@dataclass
class SchemerResult:
    """Итог проверки: отсортированные нарушения и счётчики для сводки."""

    violations: list[Violation]
    groups_checked: int
    files_checked: int


def _is_hidden(name: str) -> bool:
    return name.startswith(".")


def _visible_dirnames(dirnames: list[str]) -> list[str]:
    return sorted(name for name in dirnames if not _is_hidden(name))


def _visible_filenames(filenames: list[str]) -> list[str]:
    return sorted(name for name in filenames if not _is_hidden(name))


def _has_any_visible_file(current: Path) -> bool:
    """Рекурсивно: есть ли под `current` хотя бы один видимый файл (скрытые не обходим)."""
    for _dirpath, dirnames, filenames in os.walk(current, followlinks=False):
        dirnames[:] = _visible_dirnames(dirnames)
        if _visible_filenames(filenames):
            return True
    return False


def _matches_extension_filter(name: str, rule: ContentRule) -> bool:
    """default_rule: подходит ли `name` под её extensions/exclude_extensions.

    Оба условия независимы и комбинируются через «И»: не заданный `extensions`
    не сужает набор (стартуем со «всех файлов»), не заданный `exclude_extensions`
    ничего из набора не убирает. Оба не заданы -> подходит любой файл (прежнее
    поведение). Расширение сравнивается регистронезависимо (`Path.suffix.lower()`).
    """
    suffix = Path(name).suffix.lower()
    if rule.extensions is not None and suffix not in rule.extensions:
        return False
    if rule.exclude_extensions is not None and suffix in rule.exclude_extensions:
        return False
    return True


def _folder_name_at_level(root: Path, current: Path, rel: str, level: int) -> str:
    """Имя папки-предка `current` на `level` уровней вверх (`0` — сама `current`).

    `level`, уводящий выше корня проверки `root`, — ошибка конфига
    (`SchemeConfigError`, код возврата 1): статически это не проверить (зависит от
    фактической глубины папки в дереве), поэтому контроль здесь, а не в `config.py`.
    `level` за пределами дерева допускается вплоть до самого `root` (`level` равен
    глубине папки → имя корневой папки).
    """
    depth = len(current.relative_to(root).parts)
    if level > depth:
        raise SchemeConfigError(
            f"{rel}: mode=folder, level={level} уводит выше корня проверки "
            f"(глубина папки — {depth})"
        )
    ancestor = current if level == 0 else current.parents[level - 1]
    return ancestor.name


def _expected_text(rule: ContentRule, folder_name: str) -> str:
    """Ожидаемый текст строки: `prefix` + база + `suffix`.

    База — литеральный `text` (`mode == "text"`) либо имя папки-предка (`mode ==
    "folder"`, уровень `level` уже разрешён вызывающим в `folder_name`). Возвращённая
    строка — это ожидаемая строка целиком (`equals`) или требуемая подстрока
    (`contains`); в обоих случаях показывается в отчёте как «ожидается …».
    """
    # `text` гарантированно задан валидацией при `mode == "text"`.
    base = (rule.text if rule.text is not None else "") if rule.mode == "text" else folder_name
    return f"{rule.prefix}{base}{rule.suffix}"


def _line_matches(rule: ContentRule, actual: str, expected: str) -> bool:
    """Совпадает ли строка с уже вычисленным `expected` (с учётом `match_type`)."""
    if rule.match_type == "contains":
        return expected in actual
    return actual == expected


def _check_content(
    target: Path, rel: str, rule: ContentRule, folder_name: str
) -> Violation | None:
    """Проверить строку `line` файла: `missing_line` короче, `bad_header` не совпал.

    `folder_name` — имя папки, в которой лежит файл: нужно для правил с `mode="folder"`
    (ожидание строится от него); для `mode="text"` не используется. Файл не удалось
    прочитать (нет прав, гонка удаления, не-UTF-8 содержимое) — отдельная категория
    `read_error`, а не `missing_line`: это техническая ошибка чтения, а не
    содержательное несовпадение, и текст исключения важен для диагностики.
    """
    try:
        text = target.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        return Violation(path=rel, kind="read_error", actual=str(exc))
    lines = text.splitlines()
    expected = _expected_text(rule, folder_name)
    if len(lines) < rule.line:
        return Violation(path=rel, kind="missing_line", expected=expected)
    actual = lines[rule.line - 1]
    if not _line_matches(rule, actual, expected):
        return Violation(path=rel, kind="bad_header", expected=expected, actual=actual)
    return None


class FsSchemer:
    """Проверка структуры/контента базы знаний по декларативным группам (read-only)."""

    def __init__(self, config: SchemeConfig):
        self._config = config
        self._groups_by_name = {group.name: group for group in config.groups}

    def check(self, root: Path, *, skip_root_name: str | None = None) -> SchemerResult:
        """Обходит `root`, собирает нарушения (дедуп+сорт) и счётчики групп/файлов.

        `skip_root_name` — имя файла, лежащего НЕПОСРЕДСТВЕННО в `root`, которое надо
        игнорировать наравне со скрытыми: так исключается активный конфиг из `--config`
        с произвольным (видимым) именем, если он лежит в проверяемом корне — иначе он
        сам дал бы `loose_file` (скрытый `.fs-schemer.toml` отсеивается фильтром скрытых).
        """
        violations: set[Violation] = set()
        groups_checked = 0
        files_checked = 0
        for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
            current = Path(dirpath)
            dirnames[:] = _visible_dirnames(dirnames)
            visible_files = _visible_filenames(filenames)
            if skip_root_name is not None and current == root:
                visible_files = [name for name in visible_files if name != skip_root_name]
            group = self._groups_by_name.get(current.name)
            if group is not None:
                groups_checked = groups_checked + 1
                found = self._check_group(root, current, group, visible_files, violations)
                files_checked = files_checked + found
                if not group.strict:
                    dirnames[:] = []
            elif self._config.check_loose_files:
                self._check_loose(root, current, visible_files, violations)
        return SchemerResult(
            violations=sorted(
                violations,
                key=lambda violation: (
                    violation.path,
                    violation.kind,
                    violation.expected,
                    violation.actual,
                ),
            ),
            groups_checked=groups_checked,
            files_checked=files_checked,
        )

    def _check_loose(
        self,
        root: Path,
        current: Path,
        visible_files: list[str],
        violations: set[Violation],
    ) -> None:
        """F15: файлы напрямую в тематическом узле запрещены."""
        for name in visible_files:
            rel = (current.relative_to(root) / name).as_posix()
            violations.add(Violation(path=rel, kind="loose_file"))

    def _check_group(
        self,
        root: Path,
        current: Path,
        group: Group,
        visible_files: list[str],
        violations: set[Violation],
    ) -> int:
        """Обязательность/контент/пустота (F1–F14) для одной групповой папки.

        Возвращает число выполненных content-проверок (не число уникальных файлов —
        см. докстринг модуля).
        """
        rel_dir = current.relative_to(root)
        by_name = set(visible_files)
        files_checked = 0
        entries_by_name: dict[str, list[GroupFile]] = {}
        for group_file in group.files:
            entries_by_name.setdefault(group_file.name, []).append(group_file)

        for name, entries in entries_by_name.items():
            rel = (rel_dir / name).as_posix()
            if name not in by_name:
                if any(not entry.optional for entry in entries):
                    violations.add(Violation(path=rel, kind="missing_group_file"))
                continue
            for entry in entries:
                files_checked = files_checked + 1
                folder_name = _folder_name_at_level(root, current, rel, entry.rule.level)
                content = _check_content(current / name, rel, entry.rule, folder_name)
                if content is not None:
                    violations.add(content)

        if group.default_rule is not None:
            rule = group.default_rule
            for name in visible_files:
                if name.startswith(self._config.exclude_prefix):
                    continue
                if not _matches_extension_filter(name, rule):
                    continue
                files_checked = files_checked + 1
                rel = (rel_dir / name).as_posix()
                folder_name = _folder_name_at_level(root, current, rel, rule.level)
                content = _check_content(current / name, rel, rule, folder_name)
                if content is not None:
                    violations.add(content)

        if not _has_any_visible_file(current):
            violations.add(Violation(path=rel_dir.as_posix(), kind="empty_group"))

        return files_checked
