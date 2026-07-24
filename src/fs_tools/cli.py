"""Диспетчер `fs-tools <normalize|check|sync|scheme> [КАТАЛОГ] [ФЛАГИ]`.

Подкоманды соответствуют четырём режимам. Runner выбранного режима импортируется
лениво — внутри обработчика подкоманды, чтобы `fs-tools --help` и доступный режим
работали даже без extra другого режима (например, без `Unidecode` для нормализации
или без `requests`/`python-dotenv` для синхронизации/проверки схемы).
"""
from __future__ import annotations

import argparse
import importlib
from typing import Callable, cast

from .shared.cli import add_config_argument, add_path_argument, base_argv


def main(argv: list[str] | None = None) -> int:
    """Разобрать `fs-tools` CLI и вызвать runner выбранного режима."""
    # Normalizer-флаги объявляются через общий модуль, чтобы не дублировать контракт CLI.
    normalizer_cli_args = importlib.import_module(".normalizer.cli_args", __package__)
    add_normalizer_argument = normalizer_cli_args.add_normalizer_argument
    normalizer_argv_from_namespace = normalizer_cli_args.normalizer_argv_from_namespace

    # Sync-флаги объявляются через общий модуль, чтобы не дублировать контракт CLI.
    syncher_cli_args = importlib.import_module(".syncher.cli_args", __package__)
    add_syncher_argument = syncher_cli_args.add_syncher_argument
    syncher_argv_from_namespace = syncher_cli_args.syncher_argv_from_namespace

    parser = argparse.ArgumentParser(
        prog="fs-tools",
        description=(
            "Кросс-платформенные операции с файловой системой: нормализация имён "
            "(normalize), проверка наличия путей по правилам (check), односторонняя "
            "синхронизация каталога с сервером через rsync (sync) и проверка "
            "структуры/контента базы знаний по .fs-schemer.toml (scheme)."
        ),
    )
    subparsers = parser.add_subparsers(
        dest="mode", required=True, metavar="<normalize|check|sync|scheme>"
    )

    parser_normalize = subparsers.add_parser("normalize", help="нормализовать имена файлов и папок")
    add_path_argument(parser_normalize)
    add_config_argument(parser_normalize)
    add_normalizer_argument(parser_normalize)

    parser_check = subparsers.add_parser("check", help="проверить наличие путей по .fs-checker")
    add_path_argument(parser_check)
    add_config_argument(parser_check)

    parser_sync = subparsers.add_parser("sync", help="синхронизировать каталог с сервером (rsync)")
    add_path_argument(parser_sync)
    add_config_argument(parser_sync)
    add_syncher_argument(parser_sync)

    parser_scheme = subparsers.add_parser(
        "scheme", help="проверить структуру/контент по .fs-schemer.toml"
    )
    add_path_argument(parser_scheme)
    add_config_argument(parser_scheme)

    # Ленивый импорт режима: тянем только то, что нужно выбранной подкоманде.
    args = parser.parse_args(argv)
    if args.mode == "normalize":
        run_mode = cast(
            Callable[[list[str] | None], int],
            importlib.import_module(".normalizer.runner", __package__).main,
        )
        return run_mode(normalizer_argv_from_namespace(args))
    if args.mode == "check":
        run_mode = cast(
            Callable[[list[str] | None], int],
            importlib.import_module(".checker.runner", __package__).main,
        )
        return run_mode(base_argv(args))
    if args.mode == "sync":
        run_mode = cast(
            Callable[[list[str] | None], int],
            importlib.import_module(".syncher.runner", __package__).main,
        )
        return run_mode(syncher_argv_from_namespace(args))
    if args.mode == "scheme":
        run_mode = cast(
            Callable[[list[str] | None], int],
            importlib.import_module(".schemer.runner", __package__).main,
        )
        return run_mode(base_argv(args))
    return 1
