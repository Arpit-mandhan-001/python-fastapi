"""Locust load test for customer list, health, and analytics endpoints.

Run:
    locust -f scripts/loadtest/locustfile.py --host http://localhost:8000
"""

from locust import HttpUser, between, task


class MarketingAPIUser(HttpUser):
    wait_time = between(0.2, 1.0)
    token: str = ""

    def on_start(self) -> None:
        self.client.post(
            "/auth/register",
            json={
                "email": "loadtest@marketing.local",
                "password": "Password123!",
                "role": "manager",
            },
        )
        resp = self.client.post(
            "/auth/login",
            json={"email": "loadtest@marketing.local", "password": "Password123!"},
        )
        if resp.status_code == 200:
            self.token = resp.json()["access_token"]

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"} if self.token else {}

    @task(5)
    def list_customers(self) -> None:
        self.client.get("/customers?limit=50", headers=self.headers)

    @task(2)
    def list_campaigns(self) -> None:
        self.client.get("/campaigns", headers=self.headers)

    @task(1)
    def health(self) -> None:
        self.client.get("/health")
