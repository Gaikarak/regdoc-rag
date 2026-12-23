import pytest
from fastapi.testclient import TestClient

from regdoc.api import RateLimiter, create_app
from regdoc.service import RagService


@pytest.fixture()
def client(corpus):
    return TestClient(create_app(RagService(corpus), rate_per_minute=1000))


def test_health_stats_and_headers(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["index"]["chunks"] == 10
    s = client.get("/api/stats").json()
    assert s["documents"][0]["id"] == "synth" and "hybrid+graph" in s["modes"]
    assert (
        "default-src 'self'" in r.headers["content-security-policy"]
        and r.headers["x-content-type-options"] == "nosniff"
    )
    assert r.headers["x-request-id"]


def test_ask_returns_cited_answer(client):
    r = client.post("/api/ask", json={"question": "How often must passwords be changed?"})
    a = r.json()
    assert (
        r.status_code == 200
        and a["citations"][0]["section"] == "§ 1.3"
        and "90 days" in a["answer"]
        and a["timings_ms"]["ask"] > 0
    )


def test_ask_abstains_via_api(client):
    a = client.post("/api/ask", json={"question": "Who won the football world cup in 2010?"}).json()
    assert a["abstained"] and a["citations"] == []


@pytest.mark.parametrize(
    "body,code",
    [
        ({"question": ""}, 422),
        ({"question": "x" * 1001}, 422),
        ({"question": "ok question", "mode": "magic"}, 422),
        ({"question": "ok question", "k": 99}, 422),
        ({}, 422),
    ],
)
def test_validation(client, body, code):
    assert client.post("/api/ask", json=body).status_code == code


def test_section_endpoint_and_404(client):
    s = client.get("/api/section/synth/1.4").json()
    assert (
        s["heading"] == "Audit trails"
        and s["cites"] == ["1.6"]
        and client.get("/api/section/synth/9.9").status_code == 404
    )
    assert client.get("/api/section/synth/1.6").json()["cited_by"] == ["1.4", "1.5"]


def test_rate_limit_returns_429_with_retry_after(corpus):
    c = TestClient(create_app(RagService(corpus), rate_per_minute=3))
    codes = [c.post("/api/ask", json={"question": "password change"}).status_code for _ in range(5)]
    assert codes[:3] == [200, 200, 200] and codes[3] == 429
    assert int(c.post("/api/ask", json={"question": "password change"}).headers["retry-after"]) >= 1


def test_token_bucket_refills():
    t = [0.0]
    rl = RateLimiter(60, clock=lambda: t[0])
    assert all(rl.allow("ip")[0] for _ in range(60)) and not rl.allow("ip")[0]
    t[0] = 2.0
    assert rl.allow("ip")[0]


def test_metrics_and_ui_served(client):
    client.post("/api/ask", json={"question": "calibration of instruments"})
    m = client.get("/metrics").text
    assert "regdoc_asks_total" in m and 'regdoc_ask_latency_ms_bucket{le="+Inf"}' in m
    page = client.get("/")
    assert page.status_code == 200 and "regdoc" in page.text
    assert (
        client.get("/static/app.js").status_code == 200 and client.get("/static/app.css").status_code == 200
    )
    assert client.get("/api/eval").status_code in (200, 404)


def test_map_lists_every_section_once_and_only_links_known_ones(client):
    sections = client.get("/api/map").json()
    ids = [s["id"] for s in sections]
    assert ids and len(ids) == len(set(ids))
    assert {r for s in sections for r in s["cites"]} <= set(ids)
    assert any(s["cites"] for s in sections) and all(s["passages"] >= 1 for s in sections)


def test_vendored_files_are_cached_and_pages_are_not(client):
    assert "max-age" in client.get("/static/vendor/three-kit.js").headers["cache-control"]
    assert client.get("/").headers["cache-control"] == "no-store"
