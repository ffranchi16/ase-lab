import os

from locust import HttpUser, between, task

ADD = {"type": "add", "arguments": [2, 3]}
UPPER = {"type": "upper", "arguments": ["hello"]}


class ApiUser(HttpUser):
    wait_time = between(0.1, 0.5)

    def on_start(self):
        self.client.verify = "secrets/ca-bundle.pem"   # HTTPS, with the certificate of the gateway
        # Log in once: the token is valid for five minutes and every request reuses it (logging in is slow on purpose).
        login = self.client.post(
            "/token", name="/token",
            json={"username": "carl", "password": os.environ.get("CARL_PASSWORD", "carl-test-password")},
        )
        self.client.headers["Authorization"] = f"Bearer {login.json()['access_token']}"
        self.client.post("/operations", json=ADD)

    @task(3)
    def add(self):
        self.client.post("/operations", json=ADD)

    @task(3)
    def upper(self):
        self.client.post("/operations", json=UPPER)

    @task(1)
    def last(self):
        self.client.get("/operations/last")
