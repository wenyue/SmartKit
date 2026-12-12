"""Select the language of SmartKit's human-facing Hook messages."""

import os
import re


def chinese() -> bool:
    """Prefer an explicit supported language, then the host locale, then English."""
    for key in ('SMARTKIT_LANGUAGE', 'LC_ALL', 'LC_MESSAGES', 'LANG', 'LANGUAGE'):
        for locale in os.environ.get(key, '').split(':'):
            language = re.split(r'[-_.@]', locale.lower(), maxsplit=1)[0]
            if language in ('zh', 'en'):
                return language == 'zh'
    return False


def text(english: str, simplified_chinese: str) -> str:
    return simplified_chinese if chinese() else english
