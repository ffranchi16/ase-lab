"""Hardening of the input, the same file in every service (a real project would share it as a package).

Rules, all of them "accept only what you expect":
  * the body is small                      -> MAX_BODY bytes, otherwise 413
  * numbers are finite                     -> NaN, Infinity and 1e999 are not valid input
  * text is short and printable            -> no control characters (newlines, NUL, ...), at most MAX_TEXT characters
"""
import json
import math

from flask import jsonify
from flask.json.provider import DefaultJSONProvider

MAX_BODY = 10_000   # bytes
MAX_TEXT = 1_000    # characters of one string argument


def _reject_constant(name):
    raise ValueError(f"{name} is not allowed")


def _finite_float(text):
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("number out of range")
    return value


class StrictJSON(DefaultJSONProvider):
    """Same as Flask's JSON, but without NaN, Infinity and numbers that overflow."""

    def loads(self, s, **kwargs):
        return json.loads(s, parse_constant=_reject_constant, parse_float=_finite_float, **kwargs)


def harden(app):
    app.json = StrictJSON(app)
    app.config["MAX_CONTENT_LENGTH"] = MAX_BODY

    @app.errorhandler(413)
    def too_large(_error):
        return jsonify(error="payload_too_large", message="The request body is too large"), 413


def is_clean_text(value):
    """A string that is short and made only of printable characters."""
    return isinstance(value, str) and len(value) <= MAX_TEXT and value.isprintable()
