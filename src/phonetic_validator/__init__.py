"""Phonetic Validator. For other apps: `from phonetic_validator import lookup`."""
from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("phonetic-validator")  # from pyproject.toml, as installed
except PackageNotFoundError:  # a source checkout that was never pip-installed
    __version__ = "0+unknown"


def lookup(word: str, section: str = "", original: str = "") -> dict:
    """See `phonetic_validator.api.lookup`. Imported on first call so importing the package stays cheap."""
    from phonetic_validator.api import lookup as api_lookup
    return api_lookup(word, section, original)
