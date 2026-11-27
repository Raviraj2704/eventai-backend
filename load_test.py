import asyncio
import statistics
import time
import httpx

BASE_URL = "https://eventai-backend-8txu.onrender.com"
CONCURRENT_USERS = 100
REQUESTS_PER_USER = 4

TEST_EMAIL = "loadtest_bot@eventai.app"
TEST_PASSWORD = "LoadTestPassword123!"


async def wake_server(client: httpx.AsyncClient) -> None:
    for attempt in range(3):
        try:
            res = await client.get(f"{BASE_URL}/health", timeout=60.0)
            if res.status_code == 200:
                return
        except Exception:
            await asyncio.sleep(2)


async def get_auth_headers(client: httpx.AsyncClient) -> dict[str, str]:
    await wake_server(client)

    res = None
    for attempt in range(3):
        try:
            res = await client.post(
                f"{BASE_URL}/api/v1/auth/login",
                json={"email": TEST_EMAIL, "password": TEST_PASSWORD},
                timeout=60.0,
            )
            break
        except httpx.ReadTimeout:
            if attempt == 2:
                raise
            await asyncio.sleep(2)

    if res is not None and res.status_code == 401:
        reg = await client.post(
            f"{BASE_URL}/api/v1/auth/register",
            json={
                "email": TEST_EMAIL,
                "username": "loadtest_bot",
                "password": TEST_PASSWORD,
                "first_name": "Load",
                "last_name": "Tester",
            },
            timeout=60.0,
        )
        print(f"Auto-register status: {reg.status_code}")
        res = await client.post(
            f"{BASE_URL}/api/v1/auth/login",
            json={"email": TEST_EMAIL, "password": TEST_PASSWORD},
            timeout=60.0,
        )

    assert res is not None
    if res.status_code != 200:
        print(f"Login failed ({res.status_code}): {res.text}")
        res.raise_for_status()

    data = res.json()
    token = data.get("access_token") or data.get("data", {}).get("access_token", "")
    return {"Authorization": f"Bearer {token}"}


async def simulate_user(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    latencies: list[float],
    errors: list[str],
) -> None:
    endpoints = ["/health", "/api/v1/sessions"]
    for i in range(REQUESTS_PER_USER):
        path = endpoints[i % len(endpoints)]
        start = time.perf_counter()
        try:
            res = await client.get(f"{BASE_URL}{path}", headers=headers, timeout=30.0)
            latencies.append((time.perf_counter() - start) * 1000)
            if res.status_code >= 400:
                errors.append(f"HTTP {res.status_code} on {path}")
        except Exception as e:
            errors.append(f"{type(e).__name__}: {repr(e)}")


async def main() -> None:
    latencies: list[float] = []
    errors: list[str] = []

    limits = httpx.Limits(
        max_connections=CONCURRENT_USERS,
        max_keepalive_connections=50,
    )
    async with httpx.AsyncClient(limits=limits) as client:
        headers = await get_auth_headers(client)
        start_all = time.perf_counter()
        tasks = [
            simulate_user(client, headers, latencies, errors)
            for _ in range(CONCURRENT_USERS)
        ]
        await asyncio.gather(*tasks)

    total_time = time.perf_counter() - start_all
    total_requests = CONCURRENT_USERS * REQUESTS_PER_USER
    latencies.sort()

    p50 = statistics.median(latencies) if latencies else 0.0
    p95 = latencies[int(len(latencies) * 0.95) - 1] if latencies else 0.0

    print(f"\n--- Load Test Results ({CONCURRENT_USERS} Concurrent Users) ---")
    print(f"Total Requests : {total_requests}")
    print(f"Total Time     : {total_time:.2f}s")
    print(f"Throughput     : {total_requests / total_time:.2f} req/sec")
    print(f"Median (P50)   : {p50:.0f} ms")
    print(f"P95 Latency    : {p95:.0f} ms")
    print(f"Errors         : {len(errors)} ({(len(errors) / total_requests) * 100:.1f}%)")
    if errors:
        print(f"Sample Error   : {errors[0]}")


if __name__ == "__main__":
    asyncio.run(main())
