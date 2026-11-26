"""Minimal i18n shim reproducing pinned humanize default-locale behavior."""
from __future__ import annotations
import decimal
import gettext as gettext_module

# Type alias referenced in pinned humanize annotations (TYPE_CHECKING-only upstream).
from typing import Union
NumberOrString = Union[float, str, int, None]


def _gettext(message: str) -> str:
    return message


def _gettext_noop(message: str) -> str:
    return message


def _ngettext(singular: str, plural: str, num: int) -> str:
    return singular if num == 1 else plural


def _ngettext_noop(singular: str, plural: str) -> tuple[str, str]:
    return singular, plural


def _pgettext(msgctxt: str, message: str) -> str:
    return message


def _pgettext_noop(msgctxt: str, message: str) -> tuple[str, str]:
    return msgctxt, message


def thousands_separator() -> str:
    return ","


def decimal_separator() -> str:
    return "."
