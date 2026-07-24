"""Тесты runner: коды возврата 0/1/2/3, --profile, --dry-run, журнал, отсутствие rsync.

Также проверяется интерактивный режим: без аргумента вызывается picker, а аргумент
каталога минует диалог.
"""
import shutil
from collections.abc import Callable
from pathlib import Path

import pytest

from fs_tools.syncher import runner
from fs_tools.syncher.report import ProfileReport
from fs_tools.syncher.runner import main

# Пропуск интеграционных тестов, если в системе нет rsync.
requires_rsync = pytest.mark.skipif(shutil.which("rsync") is None, reason="rsync не установлен")


def _sync_config(source: Path, target: Path, **fields: str) -> str:
    """Вспомогательная функция для теста."""
    extra = "".join(f"{k} = {v}\n" for k, v in fields.items())
    return (
        "[[sync]]\n"
        "name = \"main\"\n"
        f'local_root = "{source.as_posix()}"\n'
        f'remote_root = "{target.as_posix()}"\n'
        f"{extra}"
    )


def test_missing_directory(capsys: pytest.CaptureFixture[str]) -> None:
    """Проверяет сценарий: missing directory."""
    assert main(["/no/such/dir/xyz"]) == 1
    assert "не найден" in capsys.readouterr().err


def test_missing_config(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Проверяет сценарий: missing config."""
    assert main([str(tmp_path)]) == 1
    assert "нет файла" in capsys.readouterr().err


def test_no_arg_uses_picker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # Без аргумента вызывается picker (нет .fs-syncher.toml → код 1).
    """Проверяет сценарий: no arg uses picker."""
    monkeypatch.setattr(runner, "rsync_available", lambda: True)
    monkeypatch.setattr("fs_tools.shared.cli.pick_directory", lambda _h, _p: str(tmp_path))
    assert main([]) == 1
    assert "нет файла" in capsys.readouterr().err


def test_path_arg_skips_picker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # С явным аргументом пути picker не вызывается.
    """Проверяет сценарий: path arg skips picker."""
    monkeypatch.setattr(runner, "rsync_available", lambda: True)

    def _boom(_h: str, _p: str) -> str:
        """Вспомогательная функция для теста."""
        raise AssertionError("picker не должен вызываться при явном path")

    monkeypatch.setattr("fs_tools.shared.cli.pick_directory", _boom)
    assert main([str(tmp_path)]) == 1
    assert "нет файла" in capsys.readouterr().err


def test_missing_rsync(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                       capsys: pytest.CaptureFixture[str]) -> None:
    """Проверяет сценарий: missing rsync."""
    (tmp_path / ".fs-syncher.toml").write_text(
        _sync_config(tmp_path, tmp_path / "dst"), encoding="utf-8"
    )
    monkeypatch.setattr(runner, "rsync_available", lambda: False)
    assert main([str(tmp_path)]) == 1
    assert "rsync" in capsys.readouterr().err


def test_config_flag_reads_named_file_from_its_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """--config читает toml с произвольным именем; корень = его каталог, picker не нужен."""
    monkeypatch.setattr(runner, "rsync_available", lambda: True)
    config_file = tmp_path / "prod.fs-syncher.toml"
    # local_root не существует -> ConfigError -> код 1 (доказывает, что файл прочитан
    # именно как конфиг, а его каталог принят за корень для относительного local_root).
    config_file.write_text(
        '[[sync]]\nname = "main"\nlocal_root = "no_such_dir"\nremote_root = "dst"\n',
        encoding="utf-8",
    )

    def _boom(_h: str, _p: str) -> str:
        """Вспомогательная функция для теста."""
        raise AssertionError("picker не должен вызываться при --config")

    monkeypatch.setattr("fs_tools.shared.cli.pick_directory", _boom)
    assert main(["--config", str(config_file)]) == 1
    assert "local_root" in capsys.readouterr().err


def test_missing_ssh_for_ssh_target(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                    capsys: pytest.CaptureFixture[str]) -> None:
    """Проверяет сценарий: missing ssh for ssh target."""
    (tmp_path / ".fs-syncher.toml").write_text(
        "[[sync]]\nname = \"m\"\nlocal_root = \".\"\nremote_root = \"host:/srv\"\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(runner, "rsync_available", lambda: True)
    monkeypatch.setattr(runner, "ssh_available", lambda: False)
    assert main([str(tmp_path)]) == 1
    assert "ssh" in capsys.readouterr().err


def test_unknown_profile(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                         capsys: pytest.CaptureFixture[str]) -> None:
    """Проверяет сценарий: unknown profile."""
    (tmp_path / ".fs-syncher.toml").write_text(
        _sync_config(tmp_path, tmp_path / "dst"), encoding="utf-8"
    )
    monkeypatch.setattr(runner, "rsync_available", lambda: True)
    assert main([str(tmp_path), "--profile", "nope"]) == 1
    assert "не найден" in capsys.readouterr().err


@requires_rsync
def test_success_and_log(tmp_path: Path, make_tree: Callable[..., Path]) -> None:
    """Проверяет сценарий: success and log."""
    source = tmp_path / "src"
    target = tmp_path / "dst"
    make_tree(source, ["a.txt", "sub/b.txt"])
    target.mkdir()
    (source / ".fs-syncher.toml").write_text(_sync_config(source, target), encoding="utf-8")
    assert main([str(source)]) == 0
    assert (target / "a.txt").exists()
    log = (source / ".fs-log.log").read_text(encoding="utf-8")
    assert "Результат:" in log
    assert "+ a.txt" in log


@requires_rsync
def test_dry_run_no_transfer_no_log(tmp_path: Path, make_tree: Callable[..., Path]) -> None:
    """Проверяет сценарий: dry run no transfer writes log."""
    source = tmp_path / "src"
    target = tmp_path / "dst"
    make_tree(source, ["a.txt"])
    target.mkdir()
    (source / ".fs-syncher.toml").write_text(_sync_config(source, target), encoding="utf-8")
    assert main([str(source), "--dry-run"]) == 0
    assert not (target / "a.txt").exists()          # dry-run ничего не передаёт
    text = (source / ".fs-log.log").read_text(encoding="utf-8")
    assert "Инструмент: syncher" in text
    assert "Режим: dry-run" in text
    assert "Результат:" in text
    assert "+ a.txt" in text


@requires_rsync
def test_delete_guard_blocks_returns_3(tmp_path: Path, make_tree: Callable[..., Path]) -> None:
    """Проверяет сценарий: delete guard blocks returns 3."""
    source = tmp_path / "src"
    target = tmp_path / "dst"
    make_tree(source, [f"f{i}.txt" for i in range(6)])
    target.mkdir()
    (source / ".fs-syncher.toml").write_text(
        _sync_config(source, target, delete="true", delete_threshold="2"), encoding="utf-8"
    )
    assert main([str(source)]) == 0                 # первый прогон — наполнение
    for i in range(6):
        (source / f"f{i}.txt").unlink()
    assert main([str(source)]) == 3                 # массовое удаление заблокировано
    assert len(list(target.iterdir())) == 6         # на сервере всё на месте
    blocked_log = (source / ".fs-log.log").read_text(encoding="utf-8")
    assert "- f0.txt" not in blocked_log         # preflight-план не логируется как факт
    assert main([str(source), "--force-delete"]) == 0
    assert not list(target.iterdir())             # после подтверждения — удалено


@requires_rsync
def test_profile_selection(tmp_path: Path, make_tree: Callable[..., Path]) -> None:
    """Проверяет сценарий: profile selection."""
    source = tmp_path / "src"
    d1 = tmp_path / "d1"
    d2 = tmp_path / "d2"
    make_tree(source, ["a.txt"])
    d1.mkdir()
    d2.mkdir()
    text = (
        "[[sync]]\n"
        "name = \"one\"\n"
        f'local_root = "{source.as_posix()}"\n'
        f'remote_root = "{d1.as_posix()}"\n'
        "[[sync]]\n"
        "name = \"two\"\n"
        f'local_root = "{source.as_posix()}"\n'
        f'remote_root = "{d2.as_posix()}"\n'
    )
    (source / ".fs-syncher.toml").write_text(text, encoding="utf-8")
    assert main([str(source), "--profile", "one"]) == 0
    assert (d1 / "a.txt").exists()
    assert not (d2 / "a.txt").exists()           # второй профиль не запускался


@requires_rsync
def test_profile_dry_run_no_log(
    tmp_path: Path,
    make_tree: Callable[..., Path],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Проверяет сценарий: profile dry run writes log."""
    source = tmp_path / "src"
    target = tmp_path / "dst"
    make_tree(source, ["a.txt"])
    target.mkdir()
    (source / ".fs-syncher.toml").write_text(
        _sync_config(source, target, dry_run="true"), encoding="utf-8"
    )
    assert main([str(source)]) == 0
    out = capsys.readouterr().out
    assert "Режим: dry-run" in out
    assert not (target / "a.txt").exists()
    log = (source / ".fs-log.log").read_text(encoding="utf-8")
    assert "Инструмент: syncher" in log
    assert "Режим: dry-run" in log
    assert "Результат:" in log


def test_errors_are_written_to_log_in_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Проверяет сценарий: errors are written to log in order."""
    source = tmp_path / "src"
    target = tmp_path / "dst"
    source.mkdir()
    target.mkdir()
    (source / ".fs-syncher.toml").write_text(_sync_config(source, target), encoding="utf-8")
    monkeypatch.setattr(runner, "rsync_available", lambda: True)
    monkeypatch.setattr(runner, "ssh_available", lambda: True)
    sent: list[str] = []
    monkeypatch.setattr(runner, "send_webhook", lambda text: bool(sent.append(text)) or True)
    monkeypatch.setattr(
        runner,
        "_run_profile",
        lambda *args, **kwargs: ProfileReport(
            name="main",
            kind="mirror",
            code=2,
            sent=["sent.txt"],
            errors=["sync failed"],
        ),
    )
    assert main([str(source)]) == 2
    assert sent == ["fs-syncher - выполнен с ошибкой."]
    assert "[main] sync failed" not in capsys.readouterr().err
    log = (source / ".fs-log.log").read_text(encoding="utf-8")
    op_ix = log.index("  + sent.txt")
    err_ix = log.index("  (ОШИБКА) [main] sync failed")
    assert op_ix < err_ix
