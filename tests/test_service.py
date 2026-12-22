"""Regression tests through the public Gateway, over HTTPS, now with a login.

Start the stack first; no private endpoint is published. The fixture clears the stored
operation through ``docker compose exec`` (not via a test-only HTTP endpoint), so every test is isolated.
WARNING: running these tests deletes the stored last operation of the chosen stack.

    sh scripts/make-secrets.sh
    docker compose up --build -d --wait
    sh scripts/seed-users.sh
    python -m pip install pytest requests flask redis "PyJWT[crypto]"
    python -m pytest -q
"""
import os
from pathlib import Path
import subprocess

import pytest
import requests

ROOT = Path(__file__).resolve().parents[1]
BASE_URL = os.environ.get("LAB05_BASE_URL", "https://localhost:5005").rstrip("/")
COMPOSE_FILE = os.environ.get("LAB05_COMPOSE_FILE", "compose.yaml")
CA_BUNDLE = os.environ.get("CA_BUNDLE", str(ROOT / "secrets" / "ca-bundle.pem"))  # we verify the gateway: no verify=False

# Run inside history: it owns the connection to the database (password, TLS and key come from its secrets).
RESET_HISTORY = """
from redis_storage import _client
_client.delete('last')
"""


def login(username, password):
    """POST /token: the access token of the user."""
    response = requests.post(
        BASE_URL + "/token", json={"username": username, "password": password}, timeout=5, verify=CA_BUNDLE
    )
    response.raise_for_status()
    return response.json()["access_token"]


class HttpResponse:
    """Wrap a requests.Response with Flask's familiar get_json() method."""

    def __init__(self, response):
        self.response = response
        self.status_code = response.status_code

    def get_json(self):
        return self.response.json()


class HttpClient:
    """Use real HTTP while retaining the exact Lab 4 test method calls; every request carries the token (if any)."""

    def __init__(self, token=None):
        self.headers = {"Authorization": f"Bearer {token}"} if token else {}

    def get(self, path):
        return HttpResponse(requests.get(BASE_URL + path, headers=self.headers, timeout=5, verify=CA_BUNDLE))

    def post(self, path, json):
        return HttpResponse(
            requests.post(BASE_URL + path, json=json, headers=self.headers, timeout=5, verify=CA_BUNDLE)
        )


@pytest.fixture(scope="session")
def all_token():
    return login("carl", os.environ.get("CARL_PASSWORD", "carl-test-password"))   # All_user: the original tests need both services


@pytest.fixture()
def client(all_token):
    try:
        subprocess.run(
            ["docker", "compose", "-f", COMPOSE_FILE, "exec", "-T", "history",
             "python", "-c", RESET_HISTORY],
            cwd=ROOT, capture_output=True, text=True, check=True, timeout=30,
        )
    except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        detail = getattr(exc, "stderr", "")
        raise RuntimeError(
            "The Compose application must be running before the HTTP tests. "
            "Create the secrets (sh scripts/make-secrets.sh) and start it with "
            "'docker compose up --build -d --wait'. " + str(detail)
        ) from exc
    yield HttpClient(all_token)


def test_add(client):
    response = client.post(
        "/operations",
        json={"type": "add", "arguments": [2, 4]},
    )

    assert response.status_code == 200
    assert response.get_json() == {
        "operation": "add",
        "arguments": [2, 4],
        "result": 6,
    }


def test_division(client):
    response = client.post(
        "/operations",
        json={"type": "div", "arguments": [10, 2]},
    )

    assert response.status_code == 200
    assert response.get_json()["result"] == 5


def test_division_by_zero(client):
    response = client.post(
        "/operations",
        json={"type": "div", "arguments": [10, 0]},
    )

    assert response.status_code == 400
    assert response.get_json()["error"] == "division_by_zero"


def test_upper(client):
    response = client.post(
        "/operations",
        json={"type": "upper", "arguments": ["hello"]},
    )

    assert response.status_code == 200
    assert response.get_json()["result"] == "HELLO"


def test_concat(client):
    response = client.post(
        "/operations",
        json={"type": "concat", "arguments": ["hello", "world"]},
    )

    assert response.status_code == 200
    assert response.get_json()["result"] == "helloworld"


def test_unknown_operation(client):
    response = client.post(
        "/operations",
        json={"type": "multiply", "arguments": [2, 3]},
    )

    assert response.status_code == 400
    assert response.get_json()["error"] == "unknown_operation"


def test_missing_arguments(client):
    response = client.post(
        "/operations",
        json={"type": "add"},
    )

    assert response.status_code == 400
    assert response.get_json()["error"] == "invalid_arguments"


def test_wrong_argument_type(client):
    response = client.post(
        "/operations",
        json={"type": "div", "arguments": ["ten", 2]},
    )

    assert response.status_code == 400
    assert response.get_json()["error"] == "invalid_arguments"


def test_last_before_any_success(client):
    response = client.get("/operations/last")

    assert response.status_code == 404
    assert response.get_json()["error"] == "no_previous_operation"


def test_last_after_success(client):
    client.post(
        "/operations",
        json={"type": "div", "arguments": [10, 2]},
    )

    response = client.get("/operations/last")

    assert response.status_code == 200
    assert response.get_json() == {
        "operation": "div",
        "arguments": [10, 2],
        "result": 5,
    }


def test_failed_operation_does_not_replace_last(client):
    client.post(
        "/operations",
        json={"type": "add", "arguments": [2, 4]},
    )
    client.post(
        "/operations",
        json={"type": "div", "arguments": [10, 0]},
    )

    response = client.get("/operations/last")

    assert response.status_code == 200
    assert response.get_json() == {
        "operation": "add",
        "arguments": [2, 4],
        "result": 6,
    }


def test_body_too_large(client):
    response = requests.post(
        BASE_URL + "/operations", data=b'{"type": "upper", "arguments": ["' + b"a" * 20_000 + b'"]}',
        headers={"Content-Type": "application/json", **client.headers}, timeout=5, verify=CA_BUNDLE,
    )

    assert response.status_code == 413
    assert response.json()["error"] == "payload_too_large"


# ---- Access control through the gateway: who may do what -------------------------------------------

def test_operation_without_token_is_unauthorized():
    response = HttpClient().post("/operations", json={"type": "add", "arguments": [1, 2]})

    assert response.status_code == 401
    assert response.get_json()["error"] == "unauthorized"


def test_last_without_token_is_unauthorized():
    assert HttpClient().get("/operations/last").status_code == 401


def test_math_user_cannot_use_string_operations():
    math = HttpClient(login("ada", os.environ.get("ADA_PASSWORD", "ada-test-password")))

    assert math.post("/operations", json={"type": "add", "arguments": [1, 2]}).status_code == 200
    forbidden = math.post("/operations", json={"type": "upper", "arguments": ["a"]})
    assert forbidden.status_code == 403
    assert forbidden.get_json()["error"] == "forbidden"


def test_text_user_cannot_use_math_operations():
    text = HttpClient(login("bob", os.environ.get("BOB_PASSWORD", "bob-test-password")))

    assert text.post("/operations", json={"type": "upper", "arguments": ["a"]}).status_code == 200
    assert text.post("/operations", json={"type": "add", "arguments": [1, 2]}).status_code == 403


def test_wrong_password_and_unknown_user_look_the_same():
    wrong = requests.post(BASE_URL + "/token", json={"username": "ada", "password": "not-her-password"}, timeout=5, verify=CA_BUNDLE)
    unknown = requests.post(BASE_URL + "/token", json={"username": "nobody", "password": "not-her-password"}, timeout=5, verify=CA_BUNDLE)

    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
