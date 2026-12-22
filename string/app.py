"""String service: execute upper/concat and notify history directly."""
import os

import requests
from access import requires
from flask import Flask, jsonify, request
from operations import concat, upper
from secure import harden, is_clean_text

app = Flask(__name__)
harden(app)
HISTORY_URL = os.environ.get("HISTORY_URL", "https://history:5005").rstrip("/")
CA_BUNDLE = os.environ.get("CA_BUNDLE", "/run/secrets/ca")  # who we trust: the certificates of the other services
REQUEST_TIMEOUT = 3


def error(code, message, status=400):
    return jsonify(error=code, message=message), status


def notify_history(record):
    """Remote replacement for Lab 4's save_last(record)."""
    try:
        response = requests.post(
            f"{HISTORY_URL}/operations", json=record, timeout=REQUEST_TIMEOUT, verify=CA_BUNDLE
        )
        response.raise_for_status()
        return None
    except requests.Timeout:
        return error("upstream_timeout", "History did not respond in time", 504)
    except requests.RequestException:
        app.logger.exception("History notification failed")
        return error("history_unavailable", "Cannot save the operation in history", 502)


@app.post("/operations")
@requires("Text_user", "All_user")
def execute():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return error("invalid_request", "Request body must be a JSON object")
    kind = body.get("type")
    arguments = body.get("arguments")
    if kind not in ("upper", "concat"):
        return error("unknown_operation", "Only upper and concat are supported")
    expected = 1 if kind == "upper" else 2
    if not isinstance(arguments, list) or len(arguments) != expected:
        return error("invalid_arguments", f"Expected {expected} argument(s)")
    if not all(is_clean_text(value) for value in arguments):
        return error("invalid_arguments", "String arguments required (printable, at most 1000 characters)")

    value = upper(*arguments) if kind == "upper" else concat(*arguments)
    record = {"operation": kind, "arguments": arguments, "result": value}
    failure = notify_history(record)
    if failure is not None:
        return failure
    return jsonify(record), 200


@app.get("/health")
def health():
    return jsonify(status="ok"), 200
