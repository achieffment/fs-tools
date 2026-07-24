"""Общий разбор аргументов CLI и валидация выбранного каталога.

Используется всеми `runner.py` и диспетчером `fs_tools.cli`, чтобы разбор
опционального позиционного `path` и приведение пути к корню не дублировались.
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from .picker import pick_directory

_PATH_HELP = "Каталог для обработки. Если не задан — выбирается интерактивно."
_CONFIG_HELP = (
    "Путь к файлу конфигурации (любое имя). Если задан — корень запуска = его каталог, "
    "а позиционный каталог игнорируется."
)


@dataclass(frozen=True)
class ModeMainSpec:
    """Параметры шаблона `run_mode_main` для конкретного CLI-режима."""

    description: str
    prog: str
    path_help: str
    header: str
    prompt: str


def make_parser(
    description: str,
    *,
    prog: str | None = None,
    path_help: str = _PATH_HELP,
) -> argparse.ArgumentParser:
    """Парсер с опциональным `path`, флагом `--config` и настраиваемым `prog`/подсказкой."""
    parser = argparse.ArgumentParser(prog=prog, description=description)
    add_path_argument(parser, path_help)
    add_config_argument(parser)
    return parser


def add_path_argument(parser: argparse.ArgumentParser, help_text: str = _PATH_HELP) -> None:
    """Добавляет опциональный позиционный `path` (общий и для подпарсеров диспетчера).

    `help_text` переопределяется режимами с отличающейся подсказкой для пользователя
    (например, чтобы явно указать интерактивный выбор каталога).
    """
    parser.add_argument("path", nargs="?", help=help_text)


def add_config_argument(parser: argparse.ArgumentParser, help_text: str = _CONFIG_HELP) -> None:
    """Добавляет опциональный `-c/--config` (общий и для подпарсеров диспетчера).

    Путь к файлу конфигурации с произвольным именем: несколько конфигов можно держать в
    одной папке под разными именами. Задан — корень запуска берётся из его каталога, и
    позиционный `path` больше не нужен (а если задан — игнорируется, `--config` важнее).
    """
    parser.add_argument("-c", "--config", metavar="CONFIG", help=help_text)


def resolve_root(target: str | None) -> Path | None:
    """Приводит выбранный путь к существующему каталогу-корню.

    Инкапсулирует `expanduser`, `resolve(strict=True)`, `is_dir()` и печать ошибок в
    `stderr`. Возвращает `Path` либо `None` (тогда вызывающий завершает с кодом 1):
    путь пуст / не найден / не каталог.
    """
    if not target:
        sys.stderr.write("Каталог не выбран.\n")
        return None
    root = Path(target).expanduser()
    try:
        root = root.resolve(strict=True)
    except OSError:
        sys.stderr.write(f"Ошибка: каталог не найден: {target}\n")
        return None
    if not root.is_dir():
        sys.stderr.write(f"Ошибка: каталог не является каталогом: {root}\n")
        return None
    return root


def choose_root(
    path: str | None,
    *,
    header: str,
    prompt: str,
) -> Path | None:
    """Вернуть валидный корень: аргумент-каталог или интерактивный выбор."""
    target = path if path else pick_directory(header, prompt)
    return resolve_root(target)


def resolve_config_file(config: str) -> Path | None:
    """Привести `--config` к существующему файлу конфигурации.

    Инкапсулирует `expanduser`, `resolve(strict=True)`, `is_file()` и печать ошибок в
    `stderr`. Возвращает `Path` файла либо `None` (тогда вызывающий завершает с кодом 1):
    путь не найден / не является файлом.
    """
    config_file = Path(config).expanduser()
    try:
        config_file = config_file.resolve(strict=True)
    except OSError:
        sys.stderr.write(f"Ошибка: файл конфига не найден: {config}\n")
        return None
    if not config_file.is_file():
        sys.stderr.write(f"Ошибка: путь к конфигу не является файлом: {config_file}\n")
        return None
    return config_file


def resolve_run_target(
    config: str | None,
    path: str | None,
    *,
    header: str,
    prompt: str,
) -> tuple[Path, Path | None] | None:
    """Определить корень запуска и путь к конфигу с учётом приоритета `--config`.

    `--config` задан → корень = каталог этого файла, а сам файл возвращается вторым
    элементом (режим читает конфиг именно из него, а не из корня под стандартным
    именем); позиционный `path` при этом игнорируется. Иначе корень выбирается обычным
    путём (`choose_root`), а второй элемент — `None` (конфиг ищется в корне под именем
    по умолчанию). `None` вместо кортежа — сигнал завершить с кодом 1.
    """
    if config:
        config_file = resolve_config_file(config)
        if config_file is None:
            return None
        return config_file.parent, config_file
    root = choose_root(path, header=header, prompt=prompt)
    if root is None:
        return None
    return root, None


class ModeRun(Protocol):
    """Сигнатура `run` режима под `dispatch_run` (корень + путь к конфигу)."""

    def __call__(self, root: Path, *, config_path: Path | None) -> int:
        """Прогнать режим в `root`; `config_path` — явный конфиг из `--config` или `None`."""


def base_argv(args: argparse.Namespace) -> list[str]:
    """argv-префикс, общий для всех режимов: `--config` и/или позиционный `path`.

    Единый источник восстановления общей части argv в диспетчере (`fs_tools.cli`) и
    режимных `*_argv_from_namespace`, чтобы проброс `--config`/каталога не дублировался.
    """
    argv: list[str] = []
    if args.config:
        argv = argv + ["--config", args.config]
    if args.path:
        argv.append(args.path)
    return argv


def dispatch_run(
    args: argparse.Namespace,
    *,
    run: ModeRun,
    header: str,
    prompt: str,
) -> int:
    """Определить корень/конфиг из разобранных аргументов и запустить `run`.

    Общий хвост всех main(): `resolve_run_target` + завершение с кодом 1 при неудаче +
    распаковка. Используется и `run_mode_main` (режимы без своих флагов), и кастомными
    main() (`normalizer`/`syncher`), чтобы этот блок не дублировался.
    """
    target = resolve_run_target(args.config, args.path, header=header, prompt=prompt)
    if target is None:
        return 1
    root, config_path = target
    return run(root, config_path=config_path)


def run_mode_main(
    *,
    argv: list[str] | None,
    spec: ModeMainSpec,
    run: ModeRun,
) -> int:
    """Общий шаблон main(): парсинг path/`--config`, выбор корня и запуск режима."""
    parser = make_parser(spec.description, prog=spec.prog, path_help=spec.path_help)
    args = parser.parse_args(argv)
    return dispatch_run(args, run=run, header=spec.header, prompt=spec.prompt)
