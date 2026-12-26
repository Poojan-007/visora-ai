import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@pytest.fixture(scope="session")
def client():
    """FastAPI test client against the real (ingested) catalogue."""
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def indexed(client):
    if client.get("/api/health").json()["index"]["product_images"] == 0:
        pytest.skip("Catalogue not ingested; run scripts/ingest_dataset.py first.")
    return True
