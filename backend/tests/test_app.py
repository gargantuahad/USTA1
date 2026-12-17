from httpx import AsyncClient

from app.core.config import settings

API = settings.API_V1_STR


async def test_health(client: AsyncClient) -> None:
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


async def test_openapi_lists_every_router(client: AsyncClient) -> None:
    response = await client.get(f"{API}/openapi.json")
    assert response.status_code == 200
    paths = response.json()["paths"]
    for prefix in ("auth", "users", "categories", "gigs", "orders", "reviews", "messages"):
        assert any(p.startswith(f"{API}/{prefix}") for p in paths), prefix


async def test_cors_allows_the_frontend_origin(client: AsyncClient) -> None:
    response = await client.options(
        f"{API}/gigs",
        headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "GET"},
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
