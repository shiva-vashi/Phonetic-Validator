"""Project exception types. Code that calls a library wraps its errors in one of these, so callers handle
the project's errors, not each library's."""
from __future__ import annotations


class ValidatorError(Exception):
    """Base for every error this project raises."""


class LlmUnavailable(ValidatorError):
    """The LLM can't be used at all (package missing, server not running): skip the LLM steps."""


class LlmError(ValidatorError):
    """One LLM call failed (timeout, server error): skip this word's answer, carry on with the next."""
