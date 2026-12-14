"""Select the language of SmartKit's human-facing Hook messages."""

import os
import re
import sys

from project_state import user_config


def _system_chinese() -> bool:
    language = os.getenv('LC_ALL') or os.getenv('LC_MESSAGES') or os.getenv('LANG')
    if language:
        return re.match(r'^zh(?:$|[-_.@])', language, re.IGNORECASE) is not None
    if sys.platform == 'win32':
        import ctypes

        # The low ten bits of a Windows LANGID identify its primary language.
        return ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3ff == 0x04
    return False


def chinese() -> bool:
    """Keep Hook output available even if the settings cannot be read."""
    try:
        _, settings = user_config.load()
    except (OSError, ValueError):
        return False
    if 'language' in settings:
        return settings['language'] == 'zh'
    return _system_chinese()


def text(english: str, simplified_chinese: str) -> str:
    return simplified_chinese if chinese() else english
