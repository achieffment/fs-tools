"""Тесты ignore: трансляция exclude/include в фильтры rsync и авто-исключения."""
from fs_tools.syncher import ARTIFACTS, build_filters, filter_args
from fs_tools.syncher.ignore import auto_exclude_filters


def test_artifacts_constant() -> None:
    """Проверяет сценарий: artifacts constant."""
    assert ARTIFACTS == (".fs-syncher.toml", ".fs-log.log", ".env")


def test_auto_exclude_filters_content() -> None:
    """Проверяет сценарий: auto exclude filters content."""
    rules = auto_exclude_filters()
    assert rules == ["- /.fs-syncher.toml", "- /.fs-log.log", "- .env"]


def test_auto_exclude_filters_with_custom_config_name() -> None:
    """config_name (кастомный конфиг из --config) добавляется в артефакты-исключения."""
    rules = auto_exclude_filters("prod.fs-syncher.toml")
    assert rules == ["- /.fs-syncher.toml", "- /.fs-log.log", "- .env", "- /prod.fs-syncher.toml"]


def test_auto_exclude_filters_default_name_not_duplicated() -> None:
    """Стандартное имя конфига уже в списке — повторно не добавляется."""
    assert auto_exclude_filters(".fs-syncher.toml") == [
        "- /.fs-syncher.toml",
        "- /.fs-log.log",
        "- .env",
    ]


def test_filter_args_excludes_custom_config() -> None:
    """filter_args прокидывает config_name в правило исключения."""
    args = filter_args(exclude=[], include=[], config_name="prod.fs-syncher.toml")
    assert "--filter=- /prod.fs-syncher.toml" in args


def test_build_filters_order() -> None:
    """Проверяет сценарий: build filters order."""
    rules = build_filters(exclude=["*.tmp"], include=["keep.tmp"])
    # сперва безусловные артефакты, затем include (+), затем exclude (-)
    assert rules[:3] == auto_exclude_filters()
    assert "+ keep.tmp" in rules
    assert "- *.tmp" in rules
    assert rules.index("+ keep.tmp") < rules.index("- *.tmp")


def test_build_filters_empty() -> None:
    # без пользовательских правил остаются только безусловные артефакты
    """Проверяет сценарий: build filters empty."""
    assert build_filters(exclude=[], include=[]) == auto_exclude_filters()


def test_artifacts_first_so_not_reincludable() -> None:
    # include артефакта не возвращает: правило-артефакт стоит раньше include
    """Проверяет сценарий: artifacts first so not reincludable."""
    rules = build_filters(exclude=[], include=[".env"])
    assert rules.index("- .env") < rules.index("+ .env")


def test_filter_args_format() -> None:
    """Проверяет сценарий: filter args format."""
    args = filter_args(exclude=["*.tmp"], include=[])
    assert all(a.startswith("--filter=") for a in args)
    assert "--filter=- *.tmp" in args
    assert "--filter=- /.fs-syncher.toml" in args
