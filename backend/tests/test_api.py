import hashlib
import hmac
import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

import src.main as main
from src.config import Config
from src.storage import Storage

HEADERS = {"X-API-Key": "test-key"}


def issue(id, number=1, title="Crash on startup", repo="acme/app", **extra):
    return {"id": id, "number": number, "title": title, "body": "", "state": "open",
            "created_at": "2024-01-01T00:00:00Z", "html_url": "https://github.com/acme/app/issues/1",
            "repository": repo, **extra}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(Config, "API_KEY", "test-key")
    monkeypatch.setattr(Config, "WEBHOOK_SECRET", "hook-secret")
    monkeypatch.setattr(Config, "STORAGE_FILE", str(tmp_path / "test.db"))
    monkeypatch.setattr(main, "storage", Storage())
    monkeypatch.setattr(main.classifier, "model_path", str(tmp_path / "model.pkl"))
    monkeypatch.setattr(main.classifier, "vectorizer_path", str(tmp_path / "vectorizer.pkl"))
    main.limiter.reset()
    with TestClient(main.app) as c:
        yield c


def send_webhook(client, payload, secret="hook-secret"):
    body = json.dumps(payload).encode()
    signature = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return client.post("/webhook", content=body, headers={"X-Hub-Signature-256": signature})


@pytest.mark.parametrize("path", ["/issues", "/stats", "/export"])
def test_data_needs_the_right_key(client, path):
    assert client.get(path).status_code in (401, 403)
    assert client.get(path, headers={"X-API-Key": "dev-secret-key"}).status_code == 401
    assert client.get(path, headers=HEADERS).status_code == 200


@pytest.mark.parametrize("path", ["/", "/login", "/dashboard"])
def test_pages_load(client, path):
    assert client.get(path).status_code == 200


def test_repository_filter_and_shared_issue_numbers(client):
    main.storage.bulk_save([issue(1, repo="acme/app"), issue(2, repo="acme/web")])
    data = client.get("/issues?repository=acme/web", headers=HEADERS).json()
    assert [i["id"] for i in data["items"]] == [2]


def test_triage_labels_issues_and_keeps_manual_corrections(client):
    main.storage.bulk_save([issue(1), issue(2, number=2, title=None)])
    assert client.patch("/issues/1", json={"label": "documentation"}, headers=HEADERS).status_code == 200
    assert client.post("/triage", headers=HEADERS).json()["processed_count"] == 2
    items = {i["id"]: i for i in client.get("/issues", headers=HEADERS).json()["items"]}
    assert items[1]["predicted_label"] == "documentation"
    assert items[2]["predicted_label"] in ("bug", "feature", "documentation")
    assert items[1]["status"] == items[2]["status"] == "triaged"


def test_label_update_rejects_bad_input(client):
    assert client.patch("/issues/999", json={"label": "bug"}, headers=HEADERS).status_code == 404
    assert client.patch("/issues/999", json={"label": "nonsense"}, headers=HEADERS).status_code == 422


def test_webhook_stores_and_triages(client):
    payload = {"action": "opened", "issue": issue(7), "repository": {"full_name": "acme/app"}}
    assert send_webhook(client, payload, secret="wrong").status_code == 401
    assert send_webhook(client, payload).status_code == 200
    (item,) = client.get("/issues?repository=acme/app", headers=HEADERS).json()["items"]
    assert item["status"] == "triaged"


def test_failed_fetch_keeps_stored_issues(client, monkeypatch):
    main.storage.bulk_save([issue(1)])

    def fail(repo):
        raise RuntimeError("GitHub is down")

    monkeypatch.setattr(main, "fetch_issues", fail)
    assert client.post("/sync?repo_name=acme/app", headers=HEADERS).status_code == 200
    assert client.get("/issues", headers=HEADERS).json()["total"] == 1


def test_older_database_is_upgraded(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    con = sqlite3.connect(path)
    con.executescript("""
        CREATE TABLE issues (id INTEGER PRIMARY KEY, number INTEGER, title TEXT, body TEXT, state TEXT,
            created_at TEXT, html_url TEXT, status TEXT, predicted_label TEXT, priority_score INTEGER);
        CREATE UNIQUE INDEX ix_issues_number ON issues (number);
        INSERT INTO issues (id, number, title) VALUES (1, 1, 'Old issue');
    """)
    con.close()
    monkeypatch.setattr(Config, "STORAGE_FILE", str(path))
    storage = Storage()
    storage.bulk_save([issue(2, number=1)])
    assert [i["title"] for i in storage.load_data()] == ["Old issue", "Crash on startup"]
