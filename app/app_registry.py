"""Central registry for applications supported by Magic Arrow.

To add an application, add one entry here. Keep launchers explicit and allowlisted.
"""
from __future__ import annotations

APP_REGISTRY = {
    "microsoft edge": {
        "aliases": ("edge", "microsoft edge", "browser"),
        "speech_aliases": (),
        "launcher": "edge",
    },
    "notepad": {
        "aliases": ("notepad", "note pad", "north bear"),
        "speech_aliases": ("Notepad", "note pad"),
        "launcher": "executable",
        "executable": "notepad.exe",
    },
    "calculator": {
        "aliases": ("calculator", "calc"),
        "speech_aliases": ("Calculator", "calc"),
        "launcher": "executable",
        "executable": "calc.exe",
    },
    "whatsapp": {
        "aliases": ("whatsapp", "whats app", "what sapp", "what is app"),
        "speech_aliases": ("WhatsApp", "what's app"),
        "launcher": "uri",
        "uri": "whatsapp:",
    },
}

_ALIAS_TO_APP = {
    alias.casefold(): app_name
    for app_name, config in APP_REGISTRY.items()
    for alias in config["aliases"]
}


def resolve_app_name(spoken_name: str) -> str | None:
    """Return the canonical display name for a known app alias."""
    key = " ".join(str(spoken_name).strip().casefold().split())
    return _ALIAS_TO_APP.get(key)


def get_app_config(app_name: str) -> dict | None:
    """Return the configuration for a canonical app name or alias."""
    canonical = resolve_app_name(app_name)
    return APP_REGISTRY.get(canonical) if canonical else None


def supported_app_names() -> tuple[str, ...]:
    return tuple(name.title() for name in APP_REGISTRY)


def speech_vocabulary() -> str:
    words = []
    for config in APP_REGISTRY.values():
        words.extend(config["speech_aliases"])
    return ", ".join(words)
