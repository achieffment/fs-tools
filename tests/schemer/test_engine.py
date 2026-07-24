"""Тесты обхода и сбора нарушений (engine): по одному кейсу на F1–F15."""
import os
from collections.abc import Callable, Iterable
from pathlib import Path

import pytest

from fs_tools.schemer import (
    FsSchemer,
    SchemeConfig,
    SchemeConfigError,
    parse_scheme_config,
)

_CONFIG = """
[defaults]
exclude_prefix = "_"

[[group]]
name = "_Knowledges"
default_rule = { line = 1, text = "# Заметки" }

  [[group.file]]
  name = "_main.md"
  line = 1
  text = "# Заметки"

  [[group.file]]
  name = "_commands.md"
  optional = true
  line = 1
  text = "# Команды"

  [[group.file]]
  name = "rules.md"
  optional = true
  line = 3
  text = "## Правила"

[[group]]
name = "_Commands"
default_rule = { line = 1, text = "# Команды" }

  [[group.file]]
  name = "_main.md"
  line = 1
  text = "# Команды"

[[group]]
name = "_Blueprints"
default_rule = { line = 1, text = "# Шаблоны" }

  [[group.file]]
  name = "_devs.md"
  optional = true
  line = 1
  text = "# Наработки"

[[group]]
name = "_Resources"
"""


def _kinds(root: Path) -> dict[str, str]:
    """path -> kind для каждого нарушения (удобно для точечных assert)."""
    return _kinds_of(parse_scheme_config(_CONFIG), root)


def _kinds_of(config: SchemeConfig, root: Path) -> dict[str, str]:
    """path -> kind для нарушений по произвольному конфигу."""
    result = FsSchemer(config).check(root)
    return {violation.path: violation.kind for violation in result.violations}


def _write(tree_root: Path, rel: str, content: str) -> None:
    target = tree_root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")


def test_f1_f2_main_missing_and_present(make_tree: Callable[[Iterable[str]], Path]) -> None:
    """F1: _main.md обязателен в _Knowledges; F2: контент строки 1 проверяется."""
    root = make_tree(["Topic/_Knowledges/"])
    kinds = _kinds(root)
    assert kinds["Topic/_Knowledges/_main.md"] == "missing_group_file"

    _write(root, "Topic/_Knowledges/_main.md", "# Заметки\n")
    assert "Topic/_Knowledges/_main.md" not in _kinds(root)


def test_f2_bad_header_reported(make_tree: Callable[[Iterable[str]], Path]) -> None:
    """F2: неверный заголовок _main.md -> bad_header."""
    root = make_tree(["Topic/_Knowledges/"])
    _write(root, "Topic/_Knowledges/_main.md", "# Другое\n")
    assert _kinds(root)["Topic/_Knowledges/_main.md"] == "bad_header"


def test_f3_default_rule_applies_to_plain_file(make_tree: Callable[[Iterable[str]], Path]) -> None:
    """F3: обычный файл (не начинающийся с _) сверяется с default_rule группы."""
    root = make_tree(["Topic/_Knowledges/"])
    _write(root, "Topic/_Knowledges/_main.md", "# Заметки\n")
    _write(root, "Topic/_Knowledges/note.md", "# Другое\n")
    assert _kinds(root)["Topic/_Knowledges/note.md"] == "bad_header"


def test_f4_f5_commands_main_required(make_tree: Callable[[Iterable[str]], Path]) -> None:
    """F4/F5: _main.md обязателен в _Commands, строка 1 == '# Команды'."""
    root = make_tree(["Topic/_Commands/"])
    assert _kinds(root)["Topic/_Commands/_main.md"] == "missing_group_file"
    _write(root, "Topic/_Commands/_main.md", "# Команды\n")
    assert "Topic/_Commands/_main.md" not in _kinds(root)


def test_f6_default_rule_commands(make_tree: Callable[[Iterable[str]], Path]) -> None:
    """F6: обычный файл в _Commands сверяется с '# Команды'."""
    root = make_tree(["Topic/_Commands/"])
    _write(root, "Topic/_Commands/_main.md", "# Команды\n")
    _write(root, "Topic/_Commands/cmd.md", "# Команды\n")
    assert "Topic/_Commands/cmd.md" not in _kinds(root)


def test_f7_devs_optional_content_checked_when_present(
    make_tree: Callable[[Iterable[str]], Path],
) -> None:
    """F7: _devs.md опционален; отсутствие не нарушение, наличие с плохим текстом — да."""
    root = make_tree(["Topic/_Blueprints/blueprint.md"])
    _write(root, "Topic/_Blueprints/blueprint.md", "# Шаблоны\n")
    assert "Topic/_Blueprints/_devs.md" not in _kinds(root)  # отсутствие — не нарушение

    _write(root, "Topic/_Blueprints/_devs.md", "# Плохо\n")
    assert _kinds(root)["Topic/_Blueprints/_devs.md"] == "bad_header"


def test_f8_default_rule_blueprints(make_tree: Callable[[Iterable[str]], Path]) -> None:
    """F8: обычный файл в _Blueprints сверяется с '# Шаблоны'."""
    root = make_tree(["Topic/_Blueprints/"])
    _write(root, "Topic/_Blueprints/tpl.md", "# Шаблоны\n")
    assert "Topic/_Blueprints/tpl.md" not in _kinds(root)


def test_f9_commands_md_optional_in_knowledges(make_tree: Callable[[Iterable[str]], Path]) -> None:
    """F9: _commands.md в _Knowledges опционален, при наличии проверяется."""
    root = make_tree(["Topic/_Knowledges/"])
    _write(root, "Topic/_Knowledges/_main.md", "# Заметки\n")
    _write(root, "Topic/_Knowledges/_commands.md", "# Не то\n")
    assert _kinds(root)["Topic/_Knowledges/_commands.md"] == "bad_header"


def test_f10_rules_md_line_three(make_tree: Callable[[Iterable[str]], Path]) -> None:
    """F10: rules.md опционален, строка 3 == '## Правила'; строка 1 также должна пройти
    default_rule группы (правила накладываются) — файл, проходящий оба, без нарушений."""
    root = make_tree(["Topic/_Knowledges/"])
    _write(root, "Topic/_Knowledges/_main.md", "# Заметки\n")
    _write(root, "Topic/_Knowledges/rules.md", "# Заметки\nline2\n## Правила\n")
    assert "Topic/_Knowledges/rules.md" not in _kinds(root)


def test_default_rule_and_group_file_overlay_both_checked(
    make_tree: Callable[[Iterable[str]], Path],
) -> None:
    """group.file и default_rule накладываются: обе проверки выполняются независимо."""
    root = make_tree(["Topic/_Knowledges/"])
    _write(root, "Topic/_Knowledges/_main.md", "# Заметки\n")
    _write(root, "Topic/_Knowledges/rules.md", "плохо\nline2\nline3\n")
    result = FsSchemer(parse_scheme_config(_CONFIG)).check(root)
    matches = {
        (violation.kind, violation.expected, violation.actual)
        for violation in result.violations
        if violation.path == "Topic/_Knowledges/rules.md"
    }
    assert matches == {
        ("bad_header", "# Заметки", "плохо"),  # default_rule группы (строка 1)
        ("bad_header", "## Правила", "line3"),  # group.file rules.md (строка 3)
    }


def test_missing_line_shorter_than_required(make_tree: Callable[[Iterable[str]], Path]) -> None:
    """Файл короче нужного числа строк для group.file -> missing_line;
    default_rule дополнительно даёт bad_header по строке 1 (наложение правил)."""
    root = make_tree(["Topic/_Knowledges/"])
    _write(root, "Topic/_Knowledges/_main.md", "# Заметки\n")
    _write(root, "Topic/_Knowledges/rules.md", "line1\n")
    matches = {
        (violation.kind, violation.expected)
        for violation in FsSchemer(parse_scheme_config(_CONFIG)).check(root).violations
        if violation.path == "Topic/_Knowledges/rules.md"
    }
    assert matches == {
        ("missing_line", "## Правила"),  # group.file rules.md (строка 3 отсутствует)
        ("bad_header", "# Заметки"),     # default_rule группы (строка 1 не совпала)
    }


def test_non_utf8_content_reports_read_error(
    make_tree: Callable[[Iterable[str]], Path],
) -> None:
    """Файл без валидного UTF-8 не роняет обход -> read_error (не missing_line)."""
    root = make_tree(["Topic/_Knowledges/"])
    _write(root, "Topic/_Knowledges/_main.md", "# Заметки\n")
    (root / "Topic/_Knowledges/rules.md").write_bytes(b"\xb2\xff\x00")
    assert _kinds(root)["Topic/_Knowledges/rules.md"] == "read_error"


@pytest.mark.skipif(os.name != "posix", reason="права файла проверяются только на POSIX")
def test_unreadable_file_reports_read_error(
    make_tree: Callable[[Iterable[str]], Path],
) -> None:
    """OSError при чтении (нет прав) -> read_error, а не missing_line."""
    root = make_tree(["Topic/_Knowledges/"])
    _write(root, "Topic/_Knowledges/_main.md", "# Заметки\n")
    target = root / "Topic/_Knowledges/rules.md"
    _write(root, "Topic/_Knowledges/rules.md", "line1\nline2\n## Правила\n")
    target.chmod(0o000)
    try:
        result = FsSchemer(parse_scheme_config(_CONFIG)).check(root)
    finally:
        target.chmod(0o644)  # иначе tmp_path не сможет удалить дерево при уборке
    matches = [
        violation for violation in result.violations
        if violation.path == "Topic/_Knowledges/rules.md"
    ]
    assert len(matches) == 1
    assert matches[0].kind == "read_error"
    assert matches[0].actual


def test_f14_empty_group_reported(make_tree: Callable[[Iterable[str]], Path]) -> None:
    """F14: полностью пустая группа (без файлов, даже вложенных) -> empty_group."""
    root = make_tree(["Topic/_Resources/"])
    assert _kinds(root)["Topic/_Resources"] == "empty_group"


def test_f14_nested_visible_file_not_empty(make_tree: Callable[[Iterable[str]], Path]) -> None:
    """F14: видимый файл во вложенной подпапке группы тоже снимает 'пусто'."""
    root = make_tree(["Topic/_Resources/Sub/"])
    _write(root, "Topic/_Resources/Sub/file.txt", "x")
    assert "Topic/_Resources" not in _kinds(root)


def test_f15_loose_file_in_theme_node_reported(make_tree: Callable[[Iterable[str]], Path]) -> None:
    """F15: файл напрямую в тематическом узле (не в групповой папке) — нарушение."""
    root = make_tree(["Topic/"])
    _write(root, "Topic/note.md", "text")
    assert _kinds(root)["Topic/note.md"] == "loose_file"


def test_f15_file_inside_group_not_loose(make_tree: Callable[[Iterable[str]], Path]) -> None:
    """Файлы внутри групповой папки не считаются loose_file."""
    root = make_tree(["Topic/_Resources/"])
    _write(root, "Topic/_Resources/x.pdf", "x")
    assert "Topic/_Resources/x.pdf" not in _kinds(root)


def test_check_loose_files_false_suppresses_f15_but_keeps_group_checks(
    make_tree: Callable[[Iterable[str]], Path],
) -> None:
    """check_loose_files=false: F15 не выдаётся, но проверки объявленных групп работают."""
    config = parse_scheme_config(
        '[defaults]\ncheck_loose_files = false\n\n'
        '[[group]]\nname = "_Inf"\n'
        '  [[group.file]]\n  name = "_main.md"\n  line = 1\n'
        '  mode = "folder"\n  level = 1\n  prefix = "# "\n'
    )
    root = make_tree(["Projects/example.com/_Inf/"])
    _write(root, "Projects/example.com/stray.php", "<?php")   # loose — игнорируется
    _write(root, "Projects/loose.md", "text")                 # loose — игнорируется
    _write(root, "Projects/example.com/_Inf/_main.md", "# example.com\n")  # проходит
    assert not FsSchemer(config).check(root).violations
    # Нарушения внутри группы при этом по-прежнему ловятся: плохой заголовок _main.md.
    _write(root, "Projects/example.com/_Inf/_main.md", "# ЧУШЬ\n")
    kinds = {
        violation.path: violation.kind
        for violation in FsSchemer(config).check(root).violations
    }
    assert kinds == {"Projects/example.com/_Inf/_main.md": "bad_header"}


def test_default_group_exempts_nested_subfolders_from_f15(
    make_tree: Callable[[Iterable[str]], Path],
) -> None:
    """strict по умолчанию false: файл во вложенной подпапке группы не даёт loose_file."""
    config = parse_scheme_config('[[group]]\nname = "_Resources"\n')
    root = make_tree(["Topic/_Resources/Lib/Sub/"])
    _write(root, "Topic/_Resources/Lib/Sub/asset.bin", "x")
    result = FsSchemer(config).check(root)
    assert not result.violations


def test_strict_group_still_reports_f15_in_subfolders(
    make_tree: Callable[[Iterable[str]], Path],
) -> None:
    """strict=true: подпапки группы заново классифицируются, F15 в них работает."""
    config = parse_scheme_config('[[group]]\nname = "_Resources"\nstrict = true\n')
    root = make_tree(["Topic/_Resources/Lib/Sub/"])
    _write(root, "Topic/_Resources/Lib/Sub/asset.bin", "x")
    result = FsSchemer(config).check(root)
    assert {violation.path: violation.kind for violation in result.violations} == {
        "Topic/_Resources/Lib/Sub/asset.bin": "loose_file",
    }


def test_non_strict_group_direct_children_still_checked(
    make_tree: Callable[[Iterable[str]], Path],
) -> None:
    """strict по умолчанию false: group.file для прямых детей группы проверяется как обычно."""
    config = parse_scheme_config(
        '[[group]]\n'
        'name = "_Resources"\n\n'
        '  [[group.file]]\n'
        '  name = "_main.md"\n'
        '  line = 1\n'
        '  text = "# Ресурсы"\n'
    )
    root = make_tree(["Topic/_Resources/Lib/"])
    _write(root, "Topic/_Resources/Lib/asset.bin", "x")
    result = FsSchemer(config).check(root)
    assert {violation.path: violation.kind for violation in result.violations} == {
        "Topic/_Resources/_main.md": "missing_group_file",
    }


def test_group_file_multiple_rules_same_name_all_applied(
    make_tree: Callable[[Iterable[str]], Path],
) -> None:
    """Несколько [[group.file]] с одинаковым name -> все content-проверки выполняются."""
    config = parse_scheme_config(
        '[[group]]\n'
        'name = "_Resources"\n\n'
        '  [[group.file]]\n'
        '  name = "note.md"\n'
        '  line = 1\n'
        '  text = "# A"\n\n'
        '  [[group.file]]\n'
        '  name = "note.md"\n'
        '  line = 2\n'
        '  text = "# B"\n'
    )
    root = make_tree(["Topic/_Resources/"])
    _write(root, "Topic/_Resources/note.md", "wrong1\nwrong2\n")
    result = FsSchemer(config).check(root)
    matches = {
        (violation.kind, violation.expected, violation.actual)
        for violation in result.violations
        if violation.path == "Topic/_Resources/note.md"
    }
    assert matches == {
        ("bad_header", "# A", "wrong1"),
        ("bad_header", "# B", "wrong2"),
    }
    assert result.files_checked == 2


def test_group_file_multiple_rules_missing_file_single_violation(
    make_tree: Callable[[Iterable[str]], Path],
) -> None:
    """Несколько записей на один name + отсутствие файла -> одно missing_group_file."""
    config = parse_scheme_config(
        '[[group]]\n'
        'name = "_Resources"\n\n'
        '  [[group.file]]\n'
        '  name = "note.md"\n'
        '  line = 1\n'
        '  text = "# A"\n\n'
        '  [[group.file]]\n'
        '  name = "note.md"\n'
        '  optional = true\n'
        '  line = 2\n'
        '  text = "# B"\n'
    )
    root = make_tree(["Topic/_Resources/"])
    result = FsSchemer(config).check(root)
    matches = [
        violation for violation in result.violations
        if violation.path == "Topic/_Resources/note.md"
    ]
    assert len(matches) == 1
    assert matches[0].kind == "missing_group_file"


def test_group_file_multiple_rules_all_optional_absent_not_required(
    make_tree: Callable[[Iterable[str]], Path],
) -> None:
    """Все записи с одним name — optional -> отсутствие файла не нарушение."""
    config = parse_scheme_config(
        '[[group]]\n'
        'name = "_Resources"\n\n'
        '  [[group.file]]\n'
        '  name = "note.md"\n'
        '  optional = true\n'
        '  line = 1\n'
        '  text = "# A"\n\n'
        '  [[group.file]]\n'
        '  name = "note.md"\n'
        '  optional = true\n'
        '  line = 2\n'
        '  text = "# B"\n'
    )
    root = make_tree(["Topic/_Resources/"])
    result = FsSchemer(config).check(root)
    assert "Topic/_Resources/note.md" not in {violation.path for violation in result.violations}


def test_fs_sch_toml_in_root_excluded_from_f15(
    make_tree: Callable[[Iterable[str]], Path],
) -> None:
    """.fs-schemer.toml в корне не даёт ложный loose_file — он скрытый (ведущая точка)."""
    root = make_tree(["_Resources/"])
    (root / ".fs-schemer.toml").write_text('[[group]]\nname = "_Resources"\n', encoding="utf-8")
    result = FsSchemer(parse_scheme_config(_CONFIG)).check(root)
    assert ".fs-schemer.toml" not in {violation.path for violation in result.violations}


def test_hidden_group_not_visited(make_tree: Callable[[Iterable[str]], Path]) -> None:
    """Скрытые каталоги не обходим: группа под '.' не проверяется."""
    root = make_tree(["Topic/.hidden/_Resources/"])
    assert not FsSchemer(parse_scheme_config(_CONFIG)).check(root).violations


def test_counters_groups_and_files_checked(make_tree: Callable[[Iterable[str]], Path]) -> None:
    """Счётчики groups_checked/files_checked отражают фактический охват."""
    root = make_tree(["Topic/_Knowledges/"])
    _write(root, "Topic/_Knowledges/_main.md", "# Заметки\n")
    result = FsSchemer(parse_scheme_config(_CONFIG)).check(root)
    assert result.groups_checked == 1
    assert result.files_checked == 1  # только _main.md — единственный видимый файл
    assert not result.violations


def test_default_rule_extensions_skips_non_matching_binary(
    make_tree: Callable[[Iterable[str]], Path],
) -> None:
    """extensions=[.md]: не-md файл не читается default_rule -> нет read_error."""
    config = parse_scheme_config(
        '[[group]]\nname = "_Resources"\n'
        'default_rule = { line = 1, text = "x", extensions = [".md"] }\n'
    )
    root = make_tree(["Topic/_Resources/"])
    _write(root, "Topic/_Resources/note.md", "x\n")
    (root / "Topic/_Resources/asset.bin").write_bytes(b"\xb2\xff\x00")
    result = FsSchemer(config).check(root)
    assert not result.violations
    assert result.files_checked == 1  # только note.md; asset.bin отфильтрован


def test_default_rule_extensions_still_checks_matching_file(
    make_tree: Callable[[Iterable[str]], Path],
) -> None:
    """extensions=[.md]: файл с подходящим расширением проверяется как обычно."""
    config = parse_scheme_config(
        '[[group]]\nname = "_Resources"\n'
        'default_rule = { line = 1, text = "# X", extensions = [".md"] }\n'
    )
    root = make_tree(["Topic/_Resources/"])
    _write(root, "Topic/_Resources/note.md", "плохо\n")
    result = FsSchemer(config).check(root)
    assert {violation.path: violation.kind for violation in result.violations} == {
        "Topic/_Resources/note.md": "bad_header",
    }


def test_default_rule_exclude_extensions_skips_listed(
    make_tree: Callable[[Iterable[str]], Path],
) -> None:
    """exclude_extensions=[.bin]: файл с этим расширением не читается (blacklist)."""
    config = parse_scheme_config(
        '[[group]]\nname = "_Resources"\n'
        'default_rule = { line = 1, text = "x", exclude_extensions = [".bin"] }\n'
    )
    root = make_tree(["Topic/_Resources/"])
    _write(root, "Topic/_Resources/note.txt", "x\n")
    (root / "Topic/_Resources/asset.bin").write_bytes(b"\xb2\xff\x00")
    result = FsSchemer(config).check(root)
    assert not result.violations
    assert result.files_checked == 1  # только note.txt; asset.bin в exclude-списке


def test_default_rule_extensions_case_insensitive(
    make_tree: Callable[[Iterable[str]], Path],
) -> None:
    """Расширение в имени файла и в конфиге сравнивается регистронезависимо."""
    config = parse_scheme_config(
        '[[group]]\nname = "_Resources"\n'
        'default_rule = { line = 1, text = "# X", extensions = [".MD"] }\n'
    )
    root = make_tree(["Topic/_Resources/"])
    _write(root, "Topic/_Resources/NOTE.Md", "# X\n")
    result = FsSchemer(config).check(root)
    assert not result.violations
    assert result.files_checked == 1


def test_folder_rule_equals_matches_group_name(
    make_tree: Callable[[Iterable[str]], Path],
) -> None:
    """mode=folder, type=equals: строка 1 == prefix + имя папки; при совпадении нарушений нет."""
    config = parse_scheme_config(
        '[[group]]\n'
        'name = "Learn"\n\n'
        '  [[group.file]]\n'
        '  name = "_main.md"\n'
        '  line = 1\n'
        '  mode = "folder"\n'
        '  prefix = "# "\n'
    )
    root = make_tree(["Topic/Learn/"])
    _write(root, "Topic/Learn/_main.md", "# Learn\n")
    assert not FsSchemer(config).check(root).violations


def test_folder_rule_equals_mismatch_reports_built_expected(
    make_tree: Callable[[Iterable[str]], Path],
) -> None:
    """mode=folder, equals: несовпадение -> bad_header с ожиданием, собранным из имени папки."""
    config = parse_scheme_config(
        '[[group]]\n'
        'name = "Learn"\n\n'
        '  [[group.file]]\n'
        '  name = "_main.md"\n'
        '  line = 1\n'
        '  mode = "folder"\n'
        '  prefix = "# "\n'
    )
    root = make_tree(["Topic/Learn/"])
    _write(root, "Topic/Learn/_main.md", "# Другое\n")
    (violation,) = [
        v for v in FsSchemer(config).check(root).violations
        if v.path == "Topic/Learn/_main.md"
    ]
    assert violation.kind == "bad_header"
    assert violation.expected == "# Learn"
    assert violation.actual == "# Другое"


def test_folder_rule_heading_level_via_prefix(
    make_tree: Callable[[Iterable[str]], Path],
) -> None:
    """Уровень заголовка регулируется prefix: '## ' требует H2-строку от имени папки."""
    config = parse_scheme_config(
        '[[group]]\n'
        'name = "Learn"\n\n'
        '  [[group.file]]\n'
        '  name = "_main.md"\n'
        '  line = 1\n'
        '  mode = "folder"\n'
        '  prefix = "## "\n'
    )
    root = make_tree(["Topic/Learn/"])
    _write(root, "Topic/Learn/_main.md", "## Learn\n")
    assert not FsSchemer(config).check(root).violations


def test_folder_rule_contains_substring(
    make_tree: Callable[[Iterable[str]], Path],
) -> None:
    """mode=folder, type=contains: имя папки достаточно встретить как подстроку строки."""
    config = parse_scheme_config(
        '[[group]]\n'
        'name = "Learn"\n\n'
        '  [[group.file]]\n'
        '  name = "_main.md"\n'
        '  line = 1\n'
        '  mode = "folder"\n'
        '  type = "contains"\n'
    )
    root = make_tree(["Topic/Learn/"])
    _write(root, "Topic/Learn/_main.md", "Раздел про Learn и прочее\n")
    assert not FsSchemer(config).check(root).violations


def test_folder_rule_contains_missing_substring_reports(
    make_tree: Callable[[Iterable[str]], Path],
) -> None:
    """mode=folder, contains: имя папки отсутствует в строке -> bad_header."""
    config = parse_scheme_config(
        '[[group]]\n'
        'name = "Learn"\n\n'
        '  [[group.file]]\n'
        '  name = "_main.md"\n'
        '  line = 1\n'
        '  mode = "folder"\n'
        '  type = "contains"\n'
    )
    root = make_tree(["Topic/Learn/"])
    _write(root, "Topic/Learn/_main.md", "совсем другое\n")
    assert _kinds_of(config, root)["Topic/Learn/_main.md"] == "bad_header"


def test_folder_rule_default_rule_applies_to_plain_files(
    make_tree: Callable[[Iterable[str]], Path],
) -> None:
    """mode=folder в default_rule распространяется на обычные файлы группы."""
    config = parse_scheme_config(
        '[[group]]\n'
        'name = "Learn"\n'
        'default_rule = { line = 1, mode = "folder", prefix = "# " }\n'
    )
    root = make_tree(["Topic/Learn/"])
    _write(root, "Topic/Learn/a.md", "# Learn\n")
    _write(root, "Topic/Learn/b.md", "# Другое\n")
    kinds = _kinds_of(config, root)
    assert "Topic/Learn/a.md" not in kinds
    assert kinds["Topic/Learn/b.md"] == "bad_header"


def test_folder_rule_missing_line_uses_built_expected(
    make_tree: Callable[[Iterable[str]], Path],
) -> None:
    """mode=folder: файл короче нужной строки -> missing_line с ожиданием от имени папки."""
    config = parse_scheme_config(
        '[[group]]\n'
        'name = "Learn"\n\n'
        '  [[group.file]]\n'
        '  name = "_main.md"\n'
        '  line = 3\n'
        '  mode = "folder"\n'
        '  prefix = "## "\n'
    )
    root = make_tree(["Topic/Learn/"])
    _write(root, "Topic/Learn/_main.md", "line1\n")
    (violation,) = [
        v for v in FsSchemer(config).check(root).violations
        if v.path == "Topic/Learn/_main.md"
    ]
    assert violation.kind == "missing_line"
    assert violation.expected == "## Learn"


def test_text_rule_prefix_and_contains_unified(
    make_tree: Callable[[Iterable[str]], Path],
) -> None:
    """mode=text + prefix + type=contains: ожидание prefix+text ищется как подстрока строки."""
    config = parse_scheme_config(
        '[[group]]\n'
        'name = "Notes"\n\n'
        '  [[group.file]]\n'
        '  name = "_main.md"\n'
        '  line = 2\n'
        '  type = "contains"\n'
        '  text = "Текст"\n'
        '  prefix = "# "\n'
    )
    root = make_tree(["Topic/Notes/"])
    _write(root, "Topic/Notes/_main.md", "первая строка\nвступление # Текст в середине\n")
    assert not FsSchemer(config).check(root).violations
    _write(root, "Topic/Notes/_main.md", "первая строка\nбез нужного\n")
    (violation,) = [
        v for v in FsSchemer(config).check(root).violations
        if v.path == "Topic/Notes/_main.md"
    ]
    assert violation.kind == "bad_header"
    assert violation.expected == "# Текст"


def test_folder_level_uses_ancestor_name(
    make_tree: Callable[[Iterable[str]], Path],
) -> None:
    """mode=folder, level=1: ожидание строится от имени РОДИТЕЛЬСКОЙ папки группы."""
    config = parse_scheme_config(
        '[[group]]\n'
        'name = "_Inf"\n\n'
        '  [[group.file]]\n'
        '  name = "_main.md"\n'
        '  line = 1\n'
        '  mode = "folder"\n'
        '  level = 1\n'
        '  prefix = "# "\n'
    )
    root = make_tree(["Projects/PHP/example.com/_Inf/"])
    # level=1 -> имя родителя _Inf, т.е. «example.com», а не имя группы «_Inf».
    _write(root, "Projects/PHP/example.com/_Inf/_main.md", "# example.com\n")
    assert not FsSchemer(config).check(root).violations
    _write(root, "Projects/PHP/example.com/_Inf/_main.md", "# _Inf\n")
    (violation,) = [
        v for v in FsSchemer(config).check(root).violations
        if v.path.endswith("_main.md")
    ]
    assert violation.kind == "bad_header"
    assert violation.expected == "# example.com"


def test_folder_level_above_root_raises(
    make_tree: Callable[[Iterable[str]], Path],
) -> None:
    """mode=folder, level выше глубины папки относительно корня -> SchemeConfigError."""
    config = parse_scheme_config(
        '[[group]]\n'
        'name = "_Inf"\n\n'
        '  [[group.file]]\n'
        '  name = "_main.md"\n'
        '  line = 1\n'
        '  mode = "folder"\n'
        '  level = 2\n'
        '  prefix = "# "\n'
    )
    # _Inf лежит прямо в корне (глубина 1); level=2 уводит выше корня.
    root = make_tree(["_Inf/"])
    _write(root, "_Inf/_main.md", "# что-то\n")
    with pytest.raises(SchemeConfigError):
        FsSchemer(config).check(root)


def test_default_rule_extensions_and_exclude_combined(
    make_tree: Callable[[Iterable[str]], Path],
) -> None:
    """extensions + exclude_extensions вместе: «И» — whitelist минус blacklist."""
    config = parse_scheme_config(
        '[[group]]\nname = "_Resources"\n'
        'default_rule = { line = 1, text = "# X", extensions = [".md", ".txt"], '
        'exclude_extensions = [".txt"] }\n'
    )
    root = make_tree(["Topic/_Resources/"])
    _write(root, "Topic/_Resources/note.md", "плохо\n")   # .md, не в exclude -> проверяется
    _write(root, "Topic/_Resources/skip.txt", "x\n")      # .txt, в exclude -> пропущен
    (root / "Topic/_Resources/asset.bin").write_bytes(b"\xb2\xff\x00")  # не в extensions
    result = FsSchemer(config).check(root)
    assert {violation.path: violation.kind for violation in result.violations} == {
        "Topic/_Resources/note.md": "bad_header",
    }
    assert result.files_checked == 1
