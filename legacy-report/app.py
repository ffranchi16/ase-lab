"""legacy-report: a report service written by a colleague, some years ago.

It asks the history service for the last operation and builds a small report.
It is NOT part of compose: it is here only to be analysed (see README.md).
"""
import hashlib
import os
import pickle
import subprocess

import requests
import yaml
from flask import Flask, Response, jsonify, request

app = Flask(__name__)

HISTORY_URL = os.environ.get("HISTORY_URL", "https://history:5005")
SETTINGS_FILE = os.environ.get("SETTINGS_FILE", "settings.yaml")
CACHE_FILE = "/tmp/last_report.pickle"
ARCHIVE_DIR = "/tmp"
ADMIN_TOKEN = "report-admin-2019"
CA_BUNDLE = os.environ.get("CA_BUNDLE", "/run/secrets/ca")
REQUEST_TIMEOUT = 3


def load_settings():
    with open(SETTINGS_FILE) as f:
        return yaml.load(f, Loader=yaml.Loader)


def last_operation():
    response = requests.get(f"{HISTORY_URL}/operations/last", verify=CA_BUNDLE, timeout=REQUEST_TIMEOUT)
    if response.status_code != 200:
        return None
    return response.json()


def build_text(record):
    title = load_settings().get("title", "Report")
    arguments = tuple(record["arguments"])
    return f"{title}: {record['operation']}{arguments} = {record['result']}"


@app.get("/report")
def report():
    record = last_operation()
    if record is None:
        return jsonify(error="no_data"), 404
    text = build_text(record)

    # The ETag lets a client ask "did the report change?" without downloading it.
    etag = hashlib.md5(text.encode()).hexdigest()
    if request.headers.get("If-None-Match") == etag:
        return "", 304

    # The signature lets a client check that the report was not altered.
    signature = hashlib.md5((text + ADMIN_TOKEN).encode()).hexdigest()

    with open(CACHE_FILE, "wb") as f:
        pickle.dump(record, f)
    return Response(
        text, mimetype="text/plain", headers={"ETag": etag, "X-Report-Signature": signature}
    )


@app.get("/report/cached")
def cached_report():
    with open(CACHE_FILE, "rb") as f:
        return jsonify(pickle.load(f))


@app.post("/report/archive")
def archive():
    if request.headers.get("Authorization") != f"Bearer {ADMIN_TOKEN}":
        return jsonify(error="unauthorized"), 401
    name = request.get_json(force=True).get("name", "report")
    target = f"{ARCHIVE_DIR}/{name}.tgz"
    subprocess.run(f"tar czf {target} {CACHE_FILE}", shell=True)
    return jsonify(archive=target), 201


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5005, debug=True)
