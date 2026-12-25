"""Shop visitors: most only look at the page, some place an order."""
from locust import HttpUser, between, task


class Visitor(HttpUser):
    wait_time = between(0.5, 1.5)

    @task(9)
    def browse(self):
        self.client.get("/", name="view shop")

    @task(1)
    def buy(self):
        # Product 1 is seeded with enough stock for every run.
        self.client.post("/orders", {"product_id": 1, "quantity": 1}, name="place order")
