import pytest
from tests.conftest import AUTH


DOMAIN_PAYLOAD = {
    "type": "domain",
    "value": "test.com",
    "status": "active",
    "source": "manual",
    "tags": ["root"],
    "metadata": {},
}


# ── CRUD ──────────────────────────────────────────────────────────────────────

def test_create_asset(client):
    r = client.post("/assets", json=DOMAIN_PAYLOAD, headers=AUTH)
    assert r.status_code == 201
    data = r.json()
    assert data["value"] == "test.com"
    assert data["type"] == "domain"
    assert "id" in data
    assert "first_seen" in data


def test_create_asset_requires_auth(client):
    r = client.post("/assets", json=DOMAIN_PAYLOAD)
    assert r.status_code == 401


def test_get_asset(client):
    created = client.post("/assets", json=DOMAIN_PAYLOAD, headers=AUTH).json()
    r = client.get(f"/assets/{created['id']}")
    assert r.status_code == 200
    assert r.json()["id"] == created["id"]


def test_get_asset_not_found(client):
    r = client.get("/assets/nonexistent-id")
    assert r.status_code == 404


def test_update_asset(client):
    created = client.post("/assets", json=DOMAIN_PAYLOAD, headers=AUTH).json()
    r = client.patch(
        f"/assets/{created['id']}",
        json={"status": "stale", "tags": ["archived-tag"]},
        headers=AUTH,
    )
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "stale"
    assert "archived-tag" in data["tags"]
    assert "root" in data["tags"]  # original tag preserved


def test_delete_asset(client):
    created = client.post("/assets", json=DOMAIN_PAYLOAD, headers=AUTH).json()
    r = client.delete(f"/assets/{created['id']}", headers=AUTH)
    assert r.status_code == 204
    assert client.get(f"/assets/{created['id']}").status_code == 404


def test_mark_stale(client):
    created = client.post("/assets", json=DOMAIN_PAYLOAD, headers=AUTH).json()
    r = client.post(f"/assets/{created['id']}/stale", headers=AUTH)
    assert r.status_code == 200
    assert r.json()["status"] == "stale"


# ── Deduplication ─────────────────────────────────────────────────────────────

def test_dedup_on_import(client):
    assets = [
        {"type": "domain", "value": "dedup.com", "source": "scan", "tags": ["a"], "metadata": {}},
        {"type": "domain", "value": "dedup.com", "source": "scan", "tags": ["b"], "metadata": {}},
    ]
    r = client.post("/assets/import", json={"assets": assets}, headers=AUTH)
    assert r.status_code == 200
    result = r.json()
    assert result["created"] == 1
    assert result["updated"] == 1

    listed = client.get("/assets?value_contains=dedup.com").json()
    assert listed["total"] == 1
    item = listed["items"][0]
    assert "a" in item["tags"] and "b" in item["tags"]


def test_dedup_idempotent_double_import(client):
    assets = [{"type": "ip_address", "value": "1.2.3.4", "source": "scan", "tags": [], "metadata": {}}]
    client.post("/assets/import", json={"assets": assets}, headers=AUTH)
    r = client.post("/assets/import", json={"assets": assets}, headers=AUTH)
    result = r.json()
    assert result["created"] == 0
    assert result["updated"] == 1

    listed = client.get("/assets?value_contains=1.2.3.4").json()
    assert listed["total"] == 1


# ── Filtering & pagination ────────────────────────────────────────────────────

def test_filter_by_type(client):
    client.post("/assets", json={**DOMAIN_PAYLOAD, "value": "a.com"}, headers=AUTH)
    client.post("/assets", json={**DOMAIN_PAYLOAD, "type": "subdomain", "value": "sub.a.com"}, headers=AUTH)

    r = client.get("/assets?type=domain")
    domains = r.json()["items"]
    assert all(d["type"] == "domain" for d in domains)


def test_filter_by_tag(client):
    client.post("/assets", json={**DOMAIN_PAYLOAD, "value": "tagged.com", "tags": ["special"]}, headers=AUTH)
    client.post("/assets", json={**DOMAIN_PAYLOAD, "value": "other.com", "tags": ["other"]}, headers=AUTH)

    r = client.get("/assets?tag=special")
    items = r.json()["items"]
    assert len(items) == 1
    assert "special" in items[0]["tags"]


def test_filter_value_contains(client):
    client.post("/assets", json={**DOMAIN_PAYLOAD, "value": "foo.example.com"}, headers=AUTH)
    client.post("/assets", json={**DOMAIN_PAYLOAD, "type": "subdomain", "value": "bar.other.com"}, headers=AUTH)

    r = client.get("/assets?value_contains=example")
    items = r.json()["items"]
    assert all("example" in i["value"] for i in items)


def test_pagination(client):
    for i in range(5):
        client.post("/assets", json={**DOMAIN_PAYLOAD, "value": f"page{i}.com"}, headers=AUTH)

    r = client.get("/assets?page=1&page_size=2")
    body = r.json()
    assert len(body["items"]) == 2
    assert body["total"] == 5
    assert body["page"] == 1


# ── Relationships ─────────────────────────────────────────────────────────────

def test_create_and_read_relationship(client):
    domain = client.post("/assets", json=DOMAIN_PAYLOAD, headers=AUTH).json()
    sub = client.post(
        "/assets",
        json={**DOMAIN_PAYLOAD, "type": "subdomain", "value": "sub.test.com"},
        headers=AUTH,
    ).json()

    r = client.post(
        "/assets/relationships",
        json={"source_id": sub["id"], "target_id": domain["id"], "relation_type": "subdomain_of"},
        headers=AUTH,
    )
    assert r.status_code == 201

    r2 = client.get(f"/assets/{sub['id']}")
    related = r2.json()["related"]
    assert len(related) == 1
    assert related[0]["relation_type"] == "subdomain_of"


# ── Lifecycle / stale reactivation ────────────────────────────────────────────

def test_stale_asset_reactivated_on_reimport(client):
    assets = [{"type": "domain", "value": "reappear.com", "source": "scan", "tags": [], "metadata": {}}]
    client.post("/assets/import", json={"assets": assets}, headers=AUTH)

    listed = client.get("/assets?value_contains=reappear.com").json()
    asset_id = listed["items"][0]["id"]
    client.post(f"/assets/{asset_id}/stale", headers=AUTH)
    assert client.get(f"/assets/{asset_id}").json()["status"] == "stale"

    client.post("/assets/import", json={"assets": assets}, headers=AUTH)
    assert client.get(f"/assets/{asset_id}").json()["status"] == "active"


# ── Malformed records ─────────────────────────────────────────────────────────

def test_malformed_records_skipped_gracefully(client):
    assets = [
        {"type": "domain", "value": "good.com", "source": "scan", "tags": [], "metadata": {}},
        {"type": "invalid_type", "value": "bad.com", "source": "scan", "tags": [], "metadata": {}},
        {"type": "domain", "value": "", "source": "scan", "tags": [], "metadata": {}},
    ]
    r = client.post("/assets/import", json={"assets": assets}, headers=AUTH)
    assert r.status_code == 200
    result = r.json()
    assert result["created"] == 1
    assert result["skipped"] == 2
