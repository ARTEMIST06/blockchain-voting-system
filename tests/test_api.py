import pytest

from blockchain_voting.app import create_app


@pytest.fixture
def client():
    app = create_app(candidates=["Alice", "Bob"], difficulty=1)
    app.config.update(TESTING=True)
    return app.test_client()


def test_health_and_candidates(client):
    assert client.get("/health").get_json() == {"status": "ok"}
    assert client.get("/candidates").get_json() == {"candidates": ["Alice", "Bob"]}


def test_full_voting_flow(client):
    r = client.post("/vote", json={"voter_id": "v1", "candidate": "Alice"})
    assert r.status_code == 201
    r = client.post("/vote", json={"voter_id": "v2", "candidate": "Bob"})
    assert r.status_code == 201

    r = client.post("/mine")
    assert r.status_code == 200
    assert r.get_json()["block"]["index"] == 1

    r = client.get("/results")
    assert r.get_json() == {"results": {"Alice": 1, "Bob": 1}, "pending_votes": 0}

    r = client.get("/validate")
    assert r.get_json() == {"valid": True, "reason": "chain is valid"}


def test_double_vote_returns_409(client):
    assert client.post("/vote", json={"voter_id": "v1", "candidate": "Alice"}).status_code == 201
    r = client.post("/vote", json={"voter_id": "v1", "candidate": "Bob"})
    assert r.status_code == 409


def test_invalid_candidate_returns_400(client):
    r = client.post("/vote", json={"voter_id": "v1", "candidate": "Nobody"})
    assert r.status_code == 400


def test_missing_fields_return_400(client):
    assert client.post("/vote", json={"voter_id": "v1"}).status_code == 400
    assert client.post("/vote", json={}).status_code == 400


def test_mine_with_no_votes_returns_400(client):
    assert client.post("/mine").status_code == 400
