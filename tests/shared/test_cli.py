"""Тесты общего CLI-хелпера `shared.cli`."""
from __future__ import annotations

from pathlib import Path

import pytest

from fs_tools.shared.cli import make_parser, resolve_config_file, resolve_run_target


def test_make_parser_defaults() -> None:
    """Проверяет сценарий: make parser defaults."""
    pars = make_parser("desc")
    args = pars.parse_args([])
    assert args.path is None
    assert args.config is None


def test_make_parser_config_flag() -> None:
    """make_parser объявляет -c/--config для всех режимов."""
    pars = make_parser("desc")
    assert pars.parse_args(["-c", "/tmp/cfg.toml"]).config == "/tmp/cfg.toml"
    assert pars.parse_args(["--config", "/tmp/cfg.toml"]).config == "/tmp/cfg.toml"


def test_resolve_config_file_returns_resolved_path(tmp_path: Path) -> None:
    """Существующий файл конфига резолвится в абсолютный путь."""
    cfg = tmp_path / "prod.toml"
    cfg.write_text("x", encoding="utf-8")
    assert resolve_config_file(str(cfg)) == cfg.resolve()


def test_resolve_config_file_missing_returns_none(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Несуществующий путь -> None и сообщение в stderr."""
    assert resolve_config_file(str(tmp_path / "nope.toml")) is None
    assert "файл конфига не найден" in capsys.readouterr().err


def test_resolve_config_file_directory_returns_none(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Путь на каталог (не файл) -> None и сообщение в stderr."""
    assert resolve_config_file(str(tmp_path)) is None
    assert "не является файлом" in capsys.readouterr().err


def test_resolve_run_target_config_wins_over_path(tmp_path: Path) -> None:
    """--config задан: корень = каталог конфига, второй элемент — путь к файлу; path игнор."""
    cfg = tmp_path / "sub" / "prod.toml"
    cfg.parent.mkdir()
    cfg.write_text("x", encoding="utf-8")
    target = resolve_run_target(str(cfg), "/other/dir", header="h", prompt="p")
    assert target == (cfg.parent.resolve(), cfg.resolve())


def test_resolve_run_target_without_config_uses_path(tmp_path: Path) -> None:
    """--config не задан: корень из позиционного path, config_path — None."""
    target = resolve_run_target(None, str(tmp_path), header="h", prompt="p")
    assert target == (tmp_path.resolve(), None)


def test_resolve_run_target_bad_config_returns_none(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """--config на несуществующий файл -> None (сигнал завершить с кодом 1)."""
    assert resolve_run_target(str(tmp_path / "nope.toml"), None, header="h", prompt="p") is None
    assert "файл конфига не найден" in capsys.readouterr().err


def test_make_parser_custom_prog_and_path_help() -> None:
    """Проверяет сценарий: make parser custom prog and path help."""
    pars = make_parser(
        "desc",
        prog="fs-syncher",
        path_help="Каталог для синхронизации. Если не задан — выбирается интерактивно.",
    )
    assert pars.prog == "fs-syncher"
    help_text = " ".join(pars.format_help().split())
    assert "Каталог для синхронизации. Если не задан — выбирается интерактивно." in help_text
