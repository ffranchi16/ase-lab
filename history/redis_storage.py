"""Redis backend of history: password, TLS, and the record is encrypted before it leaves the service.

What Redis stores is a Fernet token (an authenticated encryption of the JSON), never the record itself.
The password, the certificates and the key are Docker secrets: files under /run/secrets, not environment variables.
"""
import json
import os

import redis
from cryptography.fernet import Fernet, InvalidToken


def _read(env_name, default_path):
    with open(os.environ.get(env_name, default_path), encoding="utf-8") as f:
        return f.read().strip()


_fernet = Fernet(_read("DATA_KEY_FILE", "/run/secrets/data_key"))
_client = redis.Redis(
    host=os.environ.get("REDIS_HOST", "db"),
    port=6379,
    password=_read("REDIS_PASSWORD_FILE", "/run/secrets/redis_password"),
    ssl=True,
    ssl_ca_certs=os.environ.get("CA_BUNDLE", "/run/secrets/ca"),
    ssl_cert_reqs="required",
    ssl_check_hostname=True,
    decode_responses=True,
    socket_connect_timeout=3,
    socket_timeout=3,
)


def save_last(operation):
    token = _fernet.encrypt(json.dumps(operation).encode("utf-8")).decode("ascii")
    _client.set("last", token)


def load_last():
    token = _client.get("last")
    if token is None:
        return None
    try:
        return json.loads(_fernet.decrypt(token.encode("ascii")))
    except InvalidToken:
        return None  # not written with our key: treat it as no data
