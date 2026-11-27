from locust import HttpUser, task, between


class EventAIAttendee(HttpUser):
    # Simulate real attendees clicking every 1–3 seconds
    wait_time = between(1, 3)

    @task(3)
    def check_health(self):
        self.client.get("/health")

    @task(5)
    def browse_sessions(self):
        self.client.get("/api/v1/sessions")