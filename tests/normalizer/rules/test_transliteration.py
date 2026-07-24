"""TransliterationRule: не-ASCII -> ASCII + барьеры безопасности имени."""
import pytest

from fs_tools.normalizer.rules import TransliterationRule


# --------------------------------------------------------------------------- #
# Безопасность: транслитерация не должна вносить разделители пути / управляющие
# символы. Иначе os.rename истолковал бы их как путь и переместил/потерял объект.
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "raw",
    [
        "½", "¼", "¾", "10½", "½ доля", "naïve½", "файл ½",
        "∖обратная", "↘стрелка", "＼fullwidth",  # дают '\' через unidecode
        "пример\u2028строка", "две\u2029строки",  # дают '\n' через unidecode
    ],
)
def test_no_path_separators_introduced(name_normalizer, raw):
    """Проверяет сценарий: no path separators introduced."""
    for is_dir in (False, True):
        out = name_normalizer.normalize(raw if is_dir else raw + ".txt", is_dir=is_dir)
        assert "/" not in out
        assert "\\" not in out
        assert not any(ord(c) < 0x20 for c in out)


@pytest.mark.parametrize(
    "name, expected",
    [
        ("½.txt", "01-02.txt"),
        ("10½.dat", "10-01-02.dat"),
        ("½ доля.txt", "01-02-dolia.txt"),
    ],
)
def test_fraction_pipeline(name_normalizer, name, expected):
    """Проверяет сценарий: fraction pipeline."""
    assert name_normalizer.normalize(name, is_dir=False) == expected


def test_transliteration_rule_strips_separators():
    # Прямой контракт правила: '/' и '\' из unidecode заменяются на '-'.
    """Проверяет сценарий: transliteration rule strips separators."""
    assert "/" not in TransliterationRule().apply("½", is_dir=False)
    assert "\\" not in TransliterationRule().apply("∖", is_dir=False)


# --------------------------------------------------------------------------- #
# Мягкий/твёрдый знак: unidecode превращает 'ь'/'ъ' в апостроф — мы его убираем.
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "name, expected",
    [
        ("Письмо", "pismo"),
        ("автомобиль", "avtomobil"),
        ("секретарь", "sekretar"),
        ("подъезд", "podezd"),
        ("Объявление", "obiavlenie"),
    ],
)
def test_soft_hard_sign_removed(name_normalizer, name, expected):
    """Проверяет сценарий: soft hard sign removed."""
    assert name_normalizer.normalize(name, is_dir=False) == expected
    # Апостроф не должен появляться в имени:
    assert "'" not in name_normalizer.normalize(name, is_dir=False)


def test_ascii_apostrophe_preserved(name_normalizer):
    # ASCII-апостроф во ВХОДНОМ имени не трогаем — убираем только 'ь'/'ъ'.
    """Проверяет сценарий: ascii apostrophe preserved."""
    assert name_normalizer.normalize("O'Brien.txt", is_dir=False) == "o'brien.txt"


# --------------------------------------------------------------------------- #
# Запрещённые на Windows символы (< > : " | ? *). Транслитерация порождает их из
# типографики ('«'->'<<', '»'->'>>', '“'/'”'->'"'); их нужно вырезать, иначе
# одиночный '<' в середине имени ломает os.rename на Windows (WinError 123).
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "raw",
    [
        "«ёлочки»", "ООО «Печоралифтсервис»", "“кавычки”", "„нижние“",
        "файл «с» кавычками", "‹одинарные›",
    ],
)
def test_no_windows_forbidden_introduced(name_normalizer, raw):
    """Проверяет сценарий: no windows forbidden introduced."""
    for is_dir in (False, True):
        out = name_normalizer.normalize(raw if is_dir else raw + ".txt", is_dir=is_dir)
        assert not any(char in out for char in "<>:\"|?*")


@pytest.mark.parametrize(
    "name, expected",
    [
        ("«Печоралифтсервис».txt", "pechoraliftservis.txt"),
        ("ООО «Рога и Копыта».doc", "ooo-roga-i-kopyta.doc"),
    ],
)
def test_guillemets_pipeline(name_normalizer, name, expected):
    """Проверяет сценарий: guillemets pipeline."""
    assert name_normalizer.normalize(name, is_dir=False) == expected


def test_transliteration_rule_removes_windows_forbidden():
    # Прямой контракт правила: '<<'/'>>' из unidecode('«»') вырезаются.
    """Проверяет сценарий: transliteration rule removes windows forbidden."""
    out = TransliterationRule().apply("«тест»", is_dir=False)
    assert "<" not in out and ">" not in out


@pytest.mark.parametrize("raw", ["½", "10½", "½ доля", "naïve½"])
def test_fraction_idempotent(name_normalizer, raw):
    """Проверяет сценарий: fraction idempotent."""
    once = name_normalizer.normalize(raw, is_dir=False)
    assert name_normalizer.normalize(once, is_dir=False) == once
