import os
import tempfile

os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test.db"
os.environ.pop("GEMINI_API_KEY", None)
os.environ["RATE_LIMIT_PER_MINUTE"] = "1000"

import pytest
from fastapi.testclient import TestClient

from backend import ai
from backend.main import app

ME = {"X-Client-Id": "a" * 32}
OTHER = {"X-Client-Id": "b" * 32}
SETUP = {"role": "Developer", "level": "fresher", "kind": "mixed", "total_questions": 2}


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def start(client):
    response = client.post("/api/interviews", json=SETUP, headers=ME)
    assert response.status_code == 201
    return response.json()


def reply(client, data, text="My answer"):
    return client.post(
        f"/api/interviews/{data['id']}/answers",
        json={"turn_id": data["current"]["turn_id"], "answer": text},
        headers=ME,
    )


def test_full_interview(client):
    first = start(client)
    second = reply(client, first).json()
    assert second["current"]["question"] != first["current"]["question"]
    done = reply(client, second).json()
    assert done["current"] is None
    assert done["report"]["demo"] is True
    assert client.get("/api/interviews", headers=ME).json()[0]["finished"] is True


def test_other_visitor_cannot_see_or_delete(client):
    data = start(client)
    url = f"/api/interviews/{data['id']}"
    assert client.get(url, headers=OTHER).status_code == 404
    assert client.delete(url, headers=OTHER).status_code == 404
    assert client.delete(url, headers=ME).status_code == 204


def test_rejects_bad_input(client):
    bad = {**SETUP, "total_questions": 50}
    assert client.post("/api/interviews", json=bad, headers=ME).status_code == 422
    assert reply(client, start(client), "   ").status_code == 422


def test_double_submit(client):
    data = start(client)
    assert reply(client, data).status_code == 200
    assert reply(client, data).status_code == 409


def test_ai_failure_can_be_retried(client, monkeypatch):
    data = start(client)

    def broken(*_args):
        raise ai.AIError("down")

    with monkeypatch.context() as patch:
        patch.setattr(ai, "next_question", broken)
        assert reply(client, data).status_code == 502
    assert reply(client, data).status_code == 200


def test_real_mode_cleans_report(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake")
    monkeypatch.setattr(ai, "_ask_model", lambda _p: {
        "overall": 15, "scores": {"technical": "7", "communication": 6, "structure": -1},
    })
    report = ai.make_report("Dev", "fresher", "mixed", [("q", "a")])
    assert report["overall"] == 10
    assert report["scores"] == {"technical": 7, "communication": 6, "structure": 0}
