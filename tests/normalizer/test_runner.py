"""CLI main(): коды возврата (0 — успех, 1 — ошибка запуска, 2 — сбои os.rename)."""
import os
from pathlib import Path

import pytest

from fs_tools.normalizer import main


def test_main_clean_run_returns_zero(tmp_path, monkeypatch, capsys):
    """Проверяет сценарий: main clean run returns zero."""
    (tmp_path / "Отчёт.txt").write_text("x")
    monkeypatch.setattr("fs_tools.shared.cli.pick_directory", lambda *a, **k: str(tmp_path))
    assert main([]) == 0
    out = capsys.readouterr().out
    assert f"Каталог: {tmp_path}" in out
    assert "Режим: production" in out
    assert "Статус: ok. Нормализация завершена успешно." in out
    assert "Сводка: переименовано: 1; пропущено: 0; конфликты: 0; ошибки: 0." in out
    assert (tmp_path / "otchiot.txt").exists()
    log = (tmp_path / ".fs-log.log").read_text(encoding="utf-8")
    assert "Инструмент: normalizer" in log
    assert "Режим: production" in log
    assert "Результат:" in log


def test_main_conflict_only_returns_zero(tmp_path, monkeypatch, capsys):
    # Конфликт — безопасный пропуск: код возврата остаётся 0.
    """Проверяет сценарий: main conflict only returns zero."""
    (tmp_path / "a b.md").write_text("a")  # -> "a-b.md"
    (tmp_path / "a-b.md").write_text("b")  # уже занято
    monkeypatch.setattr("fs_tools.shared.cli.pick_directory", lambda *a, **k: str(tmp_path))
    assert main([]) == 0
    captured = capsys.readouterr()
    out = captured.out
    err = captured.err
    assert f"Каталог: {tmp_path}" in out
    assert "Режим: production" in out
    assert "Статус: warn. Нормализация завершена с конфликтами." in out
    assert "Сводка: переименовано: 0; пропущено: 1; конфликты: 1; ошибки: 0." in out
    assert err == ""


def test_main_rename_error_returns_two(tmp_path, monkeypatch, capsys):
    """Проверяет сценарий: main rename error returns two."""
    (tmp_path / "Отчёт.txt").write_text("ДАННЫЕ")  # -> "otchiot.txt"
    class _RenameProxy:
        """Прокси `os.rename` с управляемым сбоем для целевого имени."""

        def __call__(self, source, target, *args, **kwargs):
            if Path(target).name == "otchiot.txt":
                raise OSError("симулированный сбой переименования")
            return os.rename(source, target, *args, **kwargs)

    monkeypatch.setattr("fs_tools.normalizer.engine.os.rename", _RenameProxy())
    monkeypatch.setattr("fs_tools.shared.cli.pick_directory", lambda *a, **k: str(tmp_path))
    assert main([]) == 2
    assert capsys.readouterr().err == ""
    assert (tmp_path / "Отчёт.txt").read_text() == "ДАННЫЕ"  # данные уцелели


def test_main_no_directory_returns_one(monkeypatch):
    """Проверяет сценарий: main no directory returns one."""
    monkeypatch.setattr("fs_tools.shared.cli.pick_directory", lambda *a, **k: "")
    assert main([]) == 1


def test_main_missing_directory_returns_one(tmp_path, monkeypatch):
    """Проверяет сценарий: main missing directory returns one."""
    missing = tmp_path / "нет-такого"
    monkeypatch.setattr("fs_tools.shared.cli.pick_directory", lambda *a, **k: str(missing))
    assert main([]) == 1


@pytest.mark.skipif(os.name != "posix", reason="права файла проверяются только на POSIX")
def test_main_unreadable_fs_normalizer_returns_one(tmp_path, monkeypatch, capsys):
    # .fs-normalizer ЕСТЬ, но не удалось прочитать -> код 1, а не молчаливое отключение
    # фильтра и переименование того, что должно было остаться нетронутым.
    """Проверяет сценарий: main unreadable fs normalizer returns one."""
    (tmp_path / "Отчёт.txt").write_text("x")
    ignore_file = tmp_path / ".fs-normalizer"
    ignore_file.write_text("Отчёт*\n")
    ignore_file.chmod(0o000)
    monkeypatch.setattr("fs_tools.shared.cli.pick_directory", lambda *a, **k: str(tmp_path))
    try:
        code = main([])
    finally:
        ignore_file.chmod(0o644)  # иначе tmp_path не сможет удалить дерево при уборке
    assert code == 1
    assert "Ошибка" in capsys.readouterr().err
    assert (tmp_path / "Отчёт.txt").exists()  # прогон остановлен ДО переименований


def test_argument_bypasses_picker(tmp_path, monkeypatch):
    # Аргумент-каталог минует диалог: pick_directory не вызывается.
    """Проверяет сценарий: argument bypasses picker."""
    (tmp_path / "Отчёт.txt").write_text("x")

    def _boom(*a, **k):
        """Вспомогательная функция для теста."""
        raise AssertionError("pick_directory не должен вызываться при аргументе-каталоге")

    monkeypatch.setattr("fs_tools.shared.cli.pick_directory", _boom)
    assert main([str(tmp_path)]) == 0
    assert (tmp_path / "otchiot.txt").exists()


def test_config_flag_uses_named_ignore_and_its_dir_as_root(tmp_path, monkeypatch):
    """--config задаёт фильтр с произвольным (видимым) именем; корень = его каталог.

    Имя конфига само подлежало бы нормализации («Мой Фильтр.normalizer» → «moi-filtr.normalizer»),
    но активный конфиг из --config исключается из переименования (как скрытый .fs-normalizer).
    """
    (tmp_path / "Отчёт.txt").write_text("x")
    config_file = tmp_path / "Мой Фильтр.normalizer"
    config_file.write_text("Отчёт.txt\n", encoding="utf-8")  # исключаем файл из нормализации

    def _boom(*a, **k):
        """Вспомогательная функция для теста."""
        raise AssertionError("pick_directory не должен вызываться при --config")

    monkeypatch.setattr("fs_tools.shared.cli.pick_directory", _boom)
    assert main(["--config", str(config_file)]) == 0
    assert (tmp_path / "Отчёт.txt").exists()  # исключён фильтром — не переименован
    assert (tmp_path / "otchiot.txt").exists() is False
    assert config_file.exists()  # сам конфиг не переименован
    assert not (tmp_path / "moi-filtr.normalizer").exists()


def test_config_with_apply_root_uses_external_config_and_target(tmp_path, capsys):
    """--apply-root отделяет конфиг от нормализуемого корня; активный конфиг не тронут."""
    target = tmp_path / "GDrive"
    target.mkdir()
    (target / "Отчёт.txt").write_text("x")
    (target / "Keep.txt").write_text("y")
    archive = target / "_Arch"
    archive.mkdir()
    (archive / "Отчёт.txt").write_text("z")
    config_dir = tmp_path / "cfg"
    config_dir.mkdir()
    config_file = config_dir / ".fs-nrm-gdrive"
    config_file.write_text("_Arch\nKeep.txt\n", encoding="utf-8")

    assert main(["-c", str(config_file), "--apply-root", str(target)]) == 0
    assert (target / "otchiot.txt").exists()
    assert not (target / "Отчёт.txt").exists()
    assert (target / "Keep.txt").exists()
    assert (archive / "Отчёт.txt").exists()
    assert config_file.exists()
    assert "Каталог: " + str(target.resolve()) in capsys.readouterr().out


def test_config_with_apply_root_dry_run_writes_config_log(tmp_path, capsys):
    """--dry-run с --apply-root пишет журнал рядом с конфигом, а не в целевой корень."""
    target = tmp_path / "GDrive"
    target.mkdir()
    (target / "Отчёт.txt").write_text("x")
    config_dir = tmp_path / "cfg"
    config_dir.mkdir()
    config_file = config_dir / "external.normalizer"
    config_file.write_text("_Arch\n", encoding="utf-8")

    assert main(["-c", str(config_file), "--apply-root", str(target), "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "Режим: dry-run" in out
    assert (target / "Отчёт.txt").exists()
    assert not (target / "otchiot.txt").exists()
    assert not (target / ".fs-log.log").exists()
    log = (config_dir / ".fs-log.log").read_text(encoding="utf-8")
    assert "Отчёт.txt -> otchiot.txt" in log


def test_apply_root_missing_returns_one(tmp_path, capsys):
    """Несуществующий --apply-root -> код 1."""
    assert main(["--apply-root", str(tmp_path / "nope")]) == 1
    assert "каталог не найден" in capsys.readouterr().err


def test_main_dry_run_returns_zero_without_changes(tmp_path, monkeypatch, capsys):
    """Проверяет сценарий: main dry run returns zero without changes."""
    (tmp_path / "Отчёт.txt").write_text("x")
    monkeypatch.setattr("fs_tools.shared.cli.pick_directory", lambda *a, **k: str(tmp_path))
    assert main(["--dry-run"]) == 0
    out = capsys.readouterr().out
    assert f"Каталог: {tmp_path}" in out
    assert "Режим: dry-run" in out
    assert "Статус: ok. Нормализация завершена успешно." in out
    assert "Сводка: переименовано: 1; пропущено: 0; конфликты: 0; ошибки: 0." in out
    assert "Журнал:" in out
    assert (tmp_path / "Отчёт.txt").exists()
    assert (tmp_path / "otchiot.txt").exists() is False
    text = (tmp_path / ".fs-log.log").read_text(encoding="utf-8")
    assert "Инструмент: normalizer" in text
    assert "Режим: dry-run" in text
    assert "Результат:" in text
    assert "Отчёт.txt -> otchiot.txt" in text


def test_argument_with_dry_run_bypasses_picker(tmp_path, monkeypatch):
    """Проверяет сценарий: argument with dry run bypasses picker."""
    (tmp_path / "Отчёт.txt").write_text("x")

    def _boom(*a, **k):
        """Вспомогательная функция для теста."""
        raise AssertionError("pick_directory не должен вызываться при аргументе-каталоге")

    monkeypatch.setattr("fs_tools.shared.cli.pick_directory", _boom)
    assert main([str(tmp_path), "--dry-run"]) == 0
    assert (tmp_path / "Отчёт.txt").exists()
    assert (tmp_path / "otchiot.txt").exists() is False
