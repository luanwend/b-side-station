import os
import random

from locust import HttpUser, between, task


class BSideUser(HttpUser):
    wait_time = between(0.5, 2)

    def on_start(self):
        username = os.getenv("LOAD_TEST_USERNAME")
        password = os.getenv("LOAD_TEST_PASSWORD")
        if not username or not password:
            raise RuntimeError(
                "Set LOAD_TEST_USERNAME and LOAD_TEST_PASSWORD for a synthetic account."
            )
        response = self.client.post(
            "/api/auth/login",
            json={"username": username, "password": password},
            name="/api/auth/login",
        )
        response.raise_for_status()
        self.token = response.json()["token"]
        self.headers = {"Authorization": "Bearer " + self.token}

    @task(4)
    def home(self):
        self.client.get("/api/home", headers=self.headers, name="/api/home")

    @task(3)
    def feed(self):
        self.client.get("/api/feed?limit=20", headers=self.headers, name="/api/feed")

    @task(2)
    def search(self):
        term = random.choice(("radio", "blue", "love", "night"))
        self.client.get(
            "/api/albums/search",
            params={"q": term, "limit": 20},
            headers=self.headers,
            name="/api/albums/search",
        )

    @task
    def profile(self):
        username = os.environ["LOAD_TEST_USERNAME"]
        self.client.get(
            "/api/users/" + username,
            headers=self.headers,
            name="/api/users/:username",
        )
