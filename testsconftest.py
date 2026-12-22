import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app


@pytest.fixture
def test_db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path}/test.db")
    TestingSession = sessionmaker(bind=engine)
    Base.metadata.create_all(engine)
    db = TestingSession()
    yield db
    db.close()
    engine.dispose()


@pytest.fixture
def client(test_db):
    app.dependency_overrides[get_db] = lambda: test_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def auth_headers(client):
    client.post("/auth/register", json={"email": "test@example.com", "password": "secret123"})
    res = client.post("/auth/login", json={"email": "test@example.com", "password": "secret123"})
    return {"Authorization": f"Bearer {res.json()['access_token']}"}