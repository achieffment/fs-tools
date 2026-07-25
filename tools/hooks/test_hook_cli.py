"""Проверяет общую обвязку хуков: обход, чтение файлов, событие и режимы запуска.

Здесь закреплены инварианты, которые отличают хук от обычного скрипта: он не
падает на постороннем файле и не заходит в служебные каталоги, где лежат копии
исходников (`build/`) и кэши инструментов.
"""
from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from tools.hooklib import hook_cli

_NORMALIZERS = {".md": lambda text: text.upper()}


def _shout(text: str) -> str:
    """Нормализатор-заглушка: любое содержимое считается расходящимся с формой."""
    return text.upper()


def test_non_utf8_file_is_skipped(tmp_path: Path) -> None:
    """Файл в чужой кодировке пропускается: хук не падает и содержимое не портит."""
    target = tmp_path / "broken.md"
    payload = b"\xff\xfe| a | b |\n"
    target.write_bytes(payload)
    assert hook_cli.format_file(target, _shout, write=True) is False
    assert target.read_bytes() == payload


def test_build_artifacts_and_caches_are_not_scanned(tmp_path: Path) -> None:
    """Копии исходников в `build/` и кэши инструментов в обход не попадают."""
    for relative in ("src/main.py", "build/lib/main.py", ".pytest_cache/README.md"):
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("", encoding="utf-8")
    found = [path.relative_to(tmp_path).as_posix() for path in hook_cli.iter_paths(
        tmp_path, {".py", ".md"}
    )]
    assert found == ["src/main.py"]


def test_event_paths_survives_garbage_input() -> None:
    """Событие без ожидаемой структуры не должно ронять хук — просто нет путей."""
    assert hook_cli.event_paths(io.StringIO("не json")) == []
    assert hook_cli.event_paths(io.StringIO("[1, 2]")) == []
    assert hook_cli.event_paths(io.StringIO('{"tool_input": {"file_path": 42}}')) == []


def test_event_paths_reads_file_path() -> None:
    """Из корректного события берётся путь правки."""
    event = '{"tool_name": "Edit", "tool_input": {"file_path": "/tmp/a.md"}}'
    assert hook_cli.event_paths(io.StringIO(event)) == [Path("/tmp/a.md")]


def test_project_root_contains_this_package() -> None:
    """Корень определяется по маркеру репозитория, а не по глубине вложенности модуля."""
    root = hook_cli.project_root()
    assert (root / "tools" / "hooklib" / "hook_cli.py").exists()


def test_format_file_writes_normalized_content(tmp_path: Path) -> None:
    """В режиме записи файл действительно приводится к нормальной форме."""
    target = tmp_path / "документ.md"
    target.write_text("текст\n", encoding="utf-8")
    assert hook_cli.format_file(target, _shout, write=True) is True
    assert target.read_text(encoding="utf-8") == "ТЕКСТ\n"


def test_single_file_target_is_accepted(tmp_path: Path) -> None:
    """Путь-файл обходится наравне с каталогом; чужое расширение отбрасывается."""
    good = tmp_path / "есть.md"
    other = tmp_path / "чужой.rst"
    good.write_text("", encoding="utf-8")
    other.write_text("", encoding="utf-8")
    assert list(hook_cli.iter_paths(good, {".md"})) == [good]
    assert not list(hook_cli.iter_paths(other, {".md"}))


def test_paths_mode_formats_files(tmp_path: Path) -> None:
    """Режим списка путей форматирует файлы и возвращает нулевой код."""
    target = tmp_path / "документ.md"
    target.write_text("текст\n", encoding="utf-8")
    assert hook_cli.main([str(tmp_path)], _NORMALIZERS) == 0
    assert target.read_text(encoding="utf-8") == "ТЕКСТ\n"


def test_check_mode_reports_without_writing(tmp_path: Path) -> None:
    """`--check` возвращает 1 при расхождении, файл при этом не трогает."""
    target = tmp_path / "документ.md"
    target.write_text("текст\n", encoding="utf-8")
    assert hook_cli.main(["--check", str(tmp_path)], _NORMALIZERS) == 1
    assert target.read_text(encoding="utf-8") == "текст\n"
    hook_cli.main([str(tmp_path)], _NORMALIZERS)
    assert hook_cli.main(["--check", str(tmp_path)], _NORMALIZERS) == 0


def test_hook_mode_formats_file_from_event(tmp_path: Path,
                                           monkeypatch: pytest.MonkeyPatch) -> None:
    """Основной сценарий: путь берётся из события `PostToolUse`, файл правится."""
    target = tmp_path / "документ.md"
    target.write_text("текст\n", encoding="utf-8")
    event = json.dumps({"tool_name": "Edit", "tool_input": {"file_path": str(target)}})
    monkeypatch.setattr("sys.stdin", io.StringIO(event))
    assert hook_cli.main(["--hook"], _NORMALIZERS) == 0
    assert target.read_text(encoding="utf-8") == "ТЕКСТ\n"


def test_hook_mode_ignores_foreign_suffix(tmp_path: Path,
                                          monkeypatch: pytest.MonkeyPatch) -> None:
    """Файл без объявленного нормализатора хук не трогает и кода ошибки не даёт."""
    target = tmp_path / "чужой.rst"
    target.write_text("текст\n", encoding="utf-8")
    event = json.dumps({"tool_input": {"file_path": str(target)}})
    monkeypatch.setattr("sys.stdin", io.StringIO(event))
    assert hook_cli.main(["--hook"], _NORMALIZERS) == 0
    assert target.read_text(encoding="utf-8") == "текст\n"


def test_hook_mode_survives_broken_normalizer(tmp_path: Path,
                                              monkeypatch: pytest.MonkeyPatch) -> None:
    """Дефект форматтера не должен срывать правку: событие завершается кодом 0."""
    def explode(_: str) -> str:
        raise RuntimeError("сломанный форматтер")

    target = tmp_path / "документ.md"
    target.write_text("текст\n", encoding="utf-8")
    event = json.dumps({"tool_input": {"file_path": str(target)}})
    monkeypatch.setattr("sys.stdin", io.StringIO(event))
    assert hook_cli.main(["--hook"], {".md": explode}) == 0
    assert target.read_text(encoding="utf-8") == "текст\n"
