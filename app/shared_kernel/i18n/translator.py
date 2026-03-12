from __future__ import annotations

import gettext
import os
from contextvars import ContextVar
from functools import lru_cache
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

_LOCALES_DIR = os.path.join(os.path.dirname(__file__), "locales")

# Supported locales (hyphenated public names -> Babel underscore dir names)
_LOCALE_MAP: dict[str, str] = {
    "en": "en",
    "zh-Hans": "zh_Hans",
    "zh-Hant": "zh_Hant",
}
_SUPPORTED = set(_LOCALE_MAP.keys())
_DEFAULT = "en"

_current_locale: ContextVar[str] = ContextVar("current_locale", default=_DEFAULT)


@lru_cache(maxsize=8)
def _load_translation(locale_dir: str) -> gettext.GNUTranslations | gettext.NullTranslations:
    try:
        return gettext.translation("messages", localedir=_LOCALES_DIR, languages=[locale_dir])
    except FileNotFoundError:
        return gettext.NullTranslations()


def get_translator(locale: str) -> Callable[[str], str]:
    """Return a gettext callable for the given locale (hyphenated or underscore)."""
    locale_dir = _LOCALE_MAP.get(locale, _LOCALE_MAP[_DEFAULT])
    return _load_translation(locale_dir).gettext


def gettext_for_request(key: str) -> str:
    """Translate key using the locale bound to the current request context."""
    return get_translator(_current_locale.get())(key)


def set_locale(locale: str) -> None:
    """Bind locale to the current async context (called by LocaleMiddleware)."""
    _current_locale.set(locale if locale in _SUPPORTED else _DEFAULT)
