import pytest
from fastapi.testclient import TestClient

from app.main import create_app


pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    "origin",
    [
        "https://seat-sure-six.vercel.app",
        "https://seat-sure-six-git-feature-login-user.vercel.app",
    ],
)
def test_cors_allows_production_and_project_preview_origins(origin: str) -> None:
    with TestClient(create_app()) as client:
        response = client.options(
            "/api/v1/auth/login",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin


def test_cors_rejects_unrelated_vercel_origin() -> None:
    with TestClient(create_app()) as client:
        response = client.options(
            "/api/v1/auth/login",
            headers={
                "Origin": "https://unrelated-project.vercel.app",
                "Access-Control-Request-Method": "POST",
            },
        )

    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers
