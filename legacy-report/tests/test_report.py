"""Behaviour tests of legacy-report. They do not need the other services.

Run them from the folder legacy-report:   python -m pytest -q

Most tests describe what the service does and must stay green while you fix it.
A few describe what it should NOT do: they are red now, and they turn green when
you fix the weaknesses (see README.md).
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import app as report_app  # noqa: E402

RECORD = {"operation": "add", "arguments": [2, 3], "result": 5}


class FakeResponse:
    def __init__(self, status_code, body=None):
        self.status_code = status_code
        self._body = body

    def json(self):
        return self._body


@pytest.fixture
def client(tmp_path, monkeypatch):
    settings = tmp_path / "settings.yaml"
    settings.write_text("title: Report\n")
    monkeypatch.setattr(report_app, "SETTINGS_FILE", str(settings))
    monkeypatch.setattr(report_app, "CACHE_FILE", str(tmp_path / "cache.pickle"))
    monkeypatch.setattr(report_app, "ARCHIVE_DIR", str(tmp_path))
    monkeypatch.setattr(report_app, "ADMIN_TOKEN", "test-token")
    monkeypatch.setattr(report_app, "SIGNING_KEY", "test-signing-key", raising=False)
    report_app.app.config["TESTING"] = True
    return report_app.app.test_client()


@pytest.fixture
def history(monkeypatch):
    """A fake history service: remembers how it was called."""
    calls = []
    answer = {"response": FakeResponse(200, RECORD)}

    def fake_get(url, **kwargs):
        calls.append((url, kwargs))
        return answer["response"]

    monkeypatch.setattr(report_app.requests, "get", fake_get)
    fake_get.calls = calls
    fake_get.answer = answer
    return fake_get


AUTH = {"Authorization": "Bearer test-token"}


# ---- behaviour: must stay green -------------------------------------------------
def test_report_is_a_text_line(client, history):
    response = client.get("/report")
    assert response.status_code == 200
    assert response.get_data(as_text=True) == "Report: add(2, 3) = 5"


def test_report_has_etag_and_signature(client, history):
    response = client.get("/report")
    assert response.headers["ETag"]
    assert response.headers["X-Report-Signature"]


def test_same_etag_gives_304(client, history):
    etag = client.get("/report").headers["ETag"]
    assert client.get("/report", headers={"If-None-Match": etag}).status_code == 304


def test_no_data_gives_404(client, history):
    history.answer["response"] = FakeResponse(404)
    assert client.get("/report").status_code == 404


def test_cached_report_returns_the_last_record(client, history):
    client.get("/report")
    assert client.get("/report/cached").get_json() == RECORD


def test_archive_needs_the_token(client, history):
    assert client.post("/report/archive", json={"name": "daily"}).status_code == 401


def test_archive_is_created(client, history, tmp_path):
    client.get("/report")
    response = client.post("/report/archive", json={"name": "daily"}, headers=AUTH)
    assert response.status_code == 201
    assert os.path.exists(tmp_path / "daily.tgz")


# ---- weaknesses: red until you fix them ----------------------------------------
def test_history_is_called_with_verification_and_timeout(client, history):
    client.get("/report")
    _, kwargs = history.calls[0]
    assert kwargs.get("verify") not in (False, None), "certificate verification is off"
    assert kwargs.get("timeout"), "no timeout"


def test_archive_name_cannot_run_commands(client, history, tmp_path):
    marker = tmp_path / "pwned"
    client.get("/report")
    response = client.post("/report/archive", json={"name": f"x;touch {marker}"}, headers=AUTH)
    assert response.status_code == 400
    assert not os.path.exists(f"{marker}.tgz"), "a command was executed"


def test_settings_file_cannot_run_code(client, history, tmp_path):
    marker = tmp_path / "executed"
    settings = tmp_path / "settings.yaml"
    settings.write_text(f'title: !!python/object/apply:os.system ["touch {marker}"]\n')
    client.get("/report")
    assert not os.path.exists(marker), "the settings file executed code"
