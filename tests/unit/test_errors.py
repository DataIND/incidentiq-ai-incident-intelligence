import httpx

from app.main import create_app


async def test_unexpected_errors_are_traceable_and_reveal_nothing() -> None:
    app = create_app()

    @app.get("/broken")
    async def broken() -> None:
        raise RuntimeError("password=hunter2")

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/broken", headers={"X-Request-ID": "trace-12345"})
    assert response.status_code == 500
    assert response.json()["request_id"] == "trace-12345"
    assert response.headers["X-Request-ID"] == "trace-12345"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert "hunter2" not in response.text
