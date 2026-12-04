"""Phonetic Validator. For other apps: `from phonetic_validator import lookup`."""


def lookup(word: str, section: str = "", original: str = "") -> dict:
    """See `phonetic_validator.api.lookup`. Imported on first call so importing the package stays cheap."""
    from phonetic_validator.api import lookup as api_lookup
    return api_lookup(word, section, original)
