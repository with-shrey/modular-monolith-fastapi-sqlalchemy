"""Unit tests for translator and LocaleMiddleware."""

from app.shared_kernel.i18n.translator import get_translator, gettext_for_request, set_locale


def test_english_translation() -> None:
    t = get_translator("en")
    assert t("errors.user.not_found") == "User not found"


def test_simplified_chinese_translation() -> None:
    t = get_translator("zh-Hans")
    assert t("errors.user.not_found") == "用户未找到"


def test_traditional_chinese_translation() -> None:
    t = get_translator("zh-Hant")
    assert t("errors.user.not_found") == "找不到用戶"


def test_unknown_locale_falls_back_to_english() -> None:
    t = get_translator("fr")
    # Falls back to NullTranslations which returns the key
    result = t("errors.user.not_found")
    assert result == "User not found"  # falls back to English


def test_set_locale_affects_gettext_for_request() -> None:
    set_locale("zh-Hans")
    result = gettext_for_request("errors.user.not_found")
    assert result == "用户未找到"
    set_locale("en")


def test_unsupported_locale_defaults_to_english() -> None:
    set_locale("de")
    result = gettext_for_request("errors.user.not_found")
    assert result == "User not found"
    set_locale("en")
