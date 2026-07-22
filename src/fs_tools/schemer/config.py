"""Чтение и валидация .fs-sch.toml: декларативные группы и контент-правила.

TOML разбирается стандартным `tomllib`. Модель — типизированные `dataclass`
(`SchemeConfig`/`Group`/`GroupFile`/`ContentRule`); любое нарушение формата/валидации
поднимает `SchemeConfigError` — runner транслирует его в код возврата 1.
"""
from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

CONFIG_NAME = ".fs-sch.toml"

_DEFAULT_EXCLUDE_PREFIX = "_"

_FOLDER_MODES = ("equals", "contains")


class SchemeConfigError(Exception):
    """Файл .fs-sch.toml отсутствует или не проходит валидацию (код возврата 1)."""


@dataclass(frozen=True)
class FolderNameSpec:
    """Ожидание строки, построенное от имени папки: `prefix` + <имя папки> + `suffix`.

    Альтернатива литеральному `text` в `ContentRule`: вместо фиксированной строки
    ожидание вычисляется из имени папки, в которой лежит файл (для `group.file` и
    `default_rule` это всегда сама групповая папка). Позиция строки задаётся `line`
    родительского `ContentRule`, поэтому уровень заголовка регулируется `prefix`
    (`"# "` — H1, `"## "` — H2 и т.д.). `mode`:

    - `equals` (дефолт) — строка целиком равна `prefix + имя_папки + suffix`
      (точное совпадение заголовка вида «# <Имя>»);
    - `contains` — этот шаблон входит в строку как подстрока (гибкая проверка «в
      строке где-то встречается имя папки»; с пустыми `prefix`/`suffix` — просто
      вхождение имени).

    `prefix`/`suffix` по умолчанию пустые: `equals` без них требует строку, равную
    имени папки; `contains` без них — вхождение имени папки в строку.
    """

    prefix: str = ""
    suffix: str = ""
    mode: str = "equals"


@dataclass(frozen=True)
class ContentRule:
    """Контент-правило: 1-based номер строки и её ожидаемое содержимое.

    Ожидание задаётся ровно одним из двух взаимоисключающих способов: `text` —
    точный литеральный текст строки; `folder` — шаблон от имени папки (см.
    `FolderNameSpec`). Ровно одно из полей непусто (гарантируется валидацией).

    `extensions`/`exclude_extensions` имеют смысл только у `default_rule` (у
    `group.file` правило и так адресовано конкретному имени файла) — ограничивают
    круг «обычных» файлов группы, которые вообще читаются для контент-проверки.
    Оба независимы и комбинируются через «И»: `extensions` (whitelist) отбирает
    файлы с перечисленными расширениями, `exclude_extensions` (blacklist) из этого
    отбора убирает перечисленные. Каждое поле само по себе опционально: не задано
    `extensions` — стартовый набор «все файлы группы»; не задано
    `exclude_extensions` — из набора ничего не убирается. Оба не заданы — читаются
    все файлы группы (прежнее поведение); заданы оба сразу — валидная комбинация
    («из whitelist убрать эти»). Сравнение регистронезависимое (расширения
    нормализуются в нижний регистр).
    """

    line: int
    text: str | None = None
    folder: FolderNameSpec | None = None
    extensions: frozenset[str] | None = None
    exclude_extensions: frozenset[str] | None = None


@dataclass(frozen=True)
class GroupFile:
    """Одна запись `[[group.file]]` для конкретного имени файла в группе.

    `optional=False` — файл обязателен (F1/F4); `optional=True` — отсутствие не
    нарушение, но при наличии контент-проверка обязательна (F7/F9–F13). `name`
    не обязан быть уникален в пределах группы: несколько записей с одинаковым
    `name` — валидный способ задать несколько независимых content-проверок
    (несколько пар `line`/`text`) для одного файла; движок (`engine.py`)
    выполняет их все, а обязательность файла — «строже побеждает» (файл
    обязателен, если хотя бы одна из его записей не `optional`).
    """

    name: str
    optional: bool
    rule: ContentRule


@dataclass(frozen=True)
class Group:
    """Групповая папка: имя (basename, матчится на любой глубине) и её правила.

    По умолчанию поддерево группы непрозрачно для движка: `group.file`/
    `default_rule` по-прежнему проверяются для прямых детей папки, но обход не
    спускается в подпапки (F15 `loose_file` на них не срабатывает) — вложенность
    внутри группы (сторонние библиотеки, произвольная организация) — норма, а не
    нарушение. `strict=True` включает прежнее строгое поведение: подпапки группы
    заново классифицируются и подпадают под F15, как обычные тематические узлы.
    """

    name: str
    default_rule: ContentRule | None
    files: tuple[GroupFile, ...]
    strict: bool = False

    def files_by_name(self, name: str) -> tuple[GroupFile, ...]:
        """Найти все записи `[[group.file]]` с данным именем (в порядке объявления)."""
        return tuple(gfile for gfile in self.files if gfile.name == name)


@dataclass(frozen=True)
class SchemeConfig:
    """Разобранный .fs-sch.toml: префикс служебных файлов и упорядоченные группы.

    `apply_root` — сырое (неразрешённое) значение поля `[defaults].apply_root`:
    путь каталога, который реально обходится и проверяется, если он отличается от
    каталога, где лежит сам конфиг. `None` — поле не задано, каталог проверки =
    каталог конфига (текущее поведение). Разрешение (абсолютный/относительный,
    существование) — забота вызывающего кода (`runner.py`), не парсера.
    """

    exclude_prefix: str
    groups: tuple[Group, ...]
    apply_root: str | None = None

    def group_by_name(self, name: str) -> Group | None:
        """Найти группу по имени (регистрозависимо) или вернуть None."""
        for group in self.groups:
            if group.name == name:
                return group
        return None


def _as_str(value: Any, where: str, field_name: str) -> str:
    if not isinstance(value, str):
        raise SchemeConfigError(f"{where}: поле «{field_name}» должно быть строкой")
    return value


def _as_bool(value: Any, where: str, field_name: str) -> bool:
    if not isinstance(value, bool):
        raise SchemeConfigError(f"{where}: поле «{field_name}» должно быть true/false")
    return value


def _as_int(value: Any, where: str, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise SchemeConfigError(f"{where}: поле «{field_name}» должно быть целым числом")
    return value


def _build_extension_set(value: Any, where: str, field_name: str) -> frozenset[str]:
    if not isinstance(value, list) or not value:
        raise SchemeConfigError(f"{where}: поле «{field_name}» должно быть непустым списком строк")
    result: set[str] = set()
    for item in value:
        if not isinstance(item, str) or not item.startswith("."):
            raise SchemeConfigError(
                f"{where}: элементы «{field_name}» должны быть строками "
                "с ведущей точкой (напр. «.md»)"
            )
        result.add(item.lower())
    return frozenset(result)


def _build_folder_spec(value: Any, where: str) -> FolderNameSpec:
    if not isinstance(value, dict):
        raise SchemeConfigError(f"{where}: поле «folder» должно быть таблицей")
    place = f"{where}, folder"
    prefix = ""
    if (val := value.get("prefix")) is not None:
        prefix = _as_str(val, place, "prefix")
    suffix = ""
    if (val := value.get("suffix")) is not None:
        suffix = _as_str(val, place, "suffix")
    mode = "equals"
    if (val := value.get("mode")) is not None:
        mode = _as_str(val, place, "mode")
        if mode not in _FOLDER_MODES:
            allowed = ", ".join(_FOLDER_MODES)
            raise SchemeConfigError(f"{place}: «mode» = «{mode}», допустимо: {allowed}")
    return FolderNameSpec(prefix=prefix, suffix=suffix, mode=mode)


def _build_content_rule(bare: dict[str, Any], where: str) -> ContentRule:
    line = _as_int(bare.get("line"), where, "line")
    if line < 1:
        raise SchemeConfigError(f"{where}: поле «line» должно быть ≥ 1")
    text_bare = bare.get("text")
    folder_bare = bare.get("folder")
    if (text_bare is None) == (folder_bare is None):
        raise SchemeConfigError(f"{where}: задайте ровно одно из «text» или «folder»")
    text: str | None = None
    folder: FolderNameSpec | None = None
    if text_bare is not None:
        text = _as_str(text_bare, where, "text")
        if not text:
            raise SchemeConfigError(f"{where}: поле «text» не может быть пустым")
    else:
        folder = _build_folder_spec(folder_bare, where)
    extensions: frozenset[str] | None = None
    if (val := bare.get("extensions")) is not None:
        extensions = _build_extension_set(val, where, "extensions")
    exclude_extensions: frozenset[str] | None = None
    if (val := bare.get("exclude_extensions")) is not None:
        exclude_extensions = _build_extension_set(val, where, "exclude_extensions")
    return ContentRule(
        line=line,
        text=text,
        folder=folder,
        extensions=extensions,
        exclude_extensions=exclude_extensions,
    )


def _build_group_file(bare: dict[str, Any], group_name: str) -> GroupFile:
    where = f"группа «{group_name}»"
    name = bare.get("name")
    if not isinstance(name, str) or not name.strip():
        raise SchemeConfigError(f"{where}: поле «name» отсутствует или пустое")
    optional = False
    if (val := bare.get("optional")) is not None:
        optional = _as_bool(val, where, "optional")
    rule = _build_content_rule(bare, f"{where}, файл «{name}»")
    return GroupFile(name=name, optional=optional, rule=rule)


def _build_group(bare: dict[str, Any]) -> Group:
    name = bare.get("name")
    if not isinstance(name, str) or not name.strip():
        raise SchemeConfigError("секция [[group]]: поле «name» отсутствует или пустое")
    if "/" in name:
        raise SchemeConfigError(f"группа «{name}»: «name» не может содержать «/»")

    strict = False
    if (val := bare.get("strict")) is not None:
        strict = _as_bool(val, f"группа «{name}»", "strict")

    default_rule: ContentRule | None = None
    if (val := bare.get("default_rule")) is not None:
        if not isinstance(val, dict):
            raise SchemeConfigError(f"группа «{name}»: «default_rule» должен быть таблицей")
        default_rule = _build_content_rule(val, f"группа «{name}», default_rule")

    files_bare = bare.get("file", [])
    where = f"группа «{name}»: секция [[group.file]] должна быть массивом таблиц"
    if not isinstance(files_bare, list):
        raise SchemeConfigError(where)
    files: list[GroupFile] = []
    for file_bare in files_bare:
        if not isinstance(file_bare, dict):
            raise SchemeConfigError(where)
        files.append(_build_group_file(file_bare, name))

    return Group(name=name, default_rule=default_rule, files=tuple(files), strict=strict)


def parse_scheme_config(text: str) -> SchemeConfig:
    """Разобрать содержимое .fs-sch.toml в модель групп (без чтения файла)."""
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise SchemeConfigError(f"не удалось разобрать {CONFIG_NAME}: {exc}") from exc

    defaults = data.get("defaults", {})
    if not isinstance(defaults, dict):
        raise SchemeConfigError("секция [defaults] должна быть таблицей")
    exclude_prefix = _DEFAULT_EXCLUDE_PREFIX
    if (val := defaults.get("exclude_prefix")) is not None:
        exclude_prefix = _as_str(val, "[defaults]", "exclude_prefix")

    apply_root: str | None = None
    if (val := defaults.get("apply_root")) is not None:
        apply_root = _as_str(val, "[defaults]", "apply_root")
        if not apply_root:
            raise SchemeConfigError("[defaults]: поле «apply_root» не может быть пустым")

    groups_bare = data.get("group", [])
    if not isinstance(groups_bare, list):
        raise SchemeConfigError("секция [[group]] должна быть массивом таблиц")
    groups: list[Group] = []
    seen: set[str] = set()
    for group_bare in groups_bare:
        if not isinstance(group_bare, dict):
            raise SchemeConfigError("секция [[group]] должна быть массивом таблиц")
        group = _build_group(group_bare)
        if group.name in seen:
            raise SchemeConfigError(f"имя группы «{group.name}» не уникально")
        seen.add(group.name)
        groups.append(group)

    return SchemeConfig(exclude_prefix=exclude_prefix, groups=tuple(groups), apply_root=apply_root)


def load_scheme_config(root: Path, *, config_path: Path | None = None) -> SchemeConfig:
    """Прочитать конфиг схемы и разобрать его. Нет файла → SchemeConfigError.

    `config_path` задан (пришёл из `--config`) → читается именно этот файл с
    произвольным именем; иначе — `root/.fs-sch.toml` (текущее поведение).
    """
    path = config_path if config_path is not None else root / CONFIG_NAME
    if not path.is_file():
        raise SchemeConfigError(f"в каталоге {root} нет файла {CONFIG_NAME}")
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise SchemeConfigError(f"не удалось прочитать {path}: {exc}") from exc
    return parse_scheme_config(text)
