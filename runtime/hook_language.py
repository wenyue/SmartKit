"""Select the language of SmartKit's human-facing Hook messages."""

from project_state import user_config


def chinese() -> bool:
    """Keep Hook output available even if the settings cannot be read."""
    try:
        _, settings = user_config.load()
    except (OSError, ValueError):
        return False
    return settings.get('language') == 'zh'


def text(english: str, simplified_chinese: str) -> str:
    return simplified_chinese if chinese() else english
