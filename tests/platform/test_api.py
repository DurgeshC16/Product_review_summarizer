from concurrent.futures import ThreadPoolExecutor
from time import monotonic, sleep

import pytest
from fastapi.testclient import TestClient

from src.api.main import MAX_BODY_BYTES, create_app
from src.intelligence.schema import Product


KEY = "amazon:com:B000000001"
PRODUCT = {"platform": "amazon", "market": "com", "identifier": "B000000001"}


@pytest.fixture
def database(tmp_path):
    return f"sqlite:///{(tmp_path / 'test.sqlite').as_posix()}"


@pytest.fixture
def client(database):
    with TestClient(create_app(database, api_key=""), base_url="http://localhost") as session:
        yield session


def batch(reviews, product=None, source=None):
    return {"product": product or PRODUCT, "source": source or {"kind": "user_provided", "name": "Test fixture"},
            "reviews": reviews}


def test_empty_and_unsupported(client):
    assert client.get("/healthz").json()["status"] == "ok"
    assert client.get("/api/v1/products").json() == []
    empty = client.post("/api/summarize", json={"product_id": "B000000001"}).json()
    assert empty["status"] == "unavailable"
    assert empty["total_reviews"] == 0
    assert empty["trust_adjusted_rating"] is None
    assert client.post("/api/summarize", json={"product_id": "x", "platform": "generic"}).json()["status"] == "unsupported_platform"
    assert client.post("/api/v1/analysis", json={"product_key": KEY}).status_code == 404


def test_full_corpus_and_evidence(client):
    texts = [{"text": f"Battery life is excellent. Original fixture #{i}.", "rating": 5, "language": "en"}
             for i in range(12)]
    texts += [{"text": "बैटरी खराब है लेकिन डिलिवरी अच्छी है।", "rating": 1, "language": "hi"},
              {"text": "बॅटरी चांगली नाही. बांधणी उत्तम आहे.", "rating": 2, "language": "mr"},
              {"text": "Review with no stars."}]
    assert client.post("/api/v1/reviews", json=batch(texts)).json()["inserted"] == 15
    result = client.post("/api/v1/analysis", json={"product_key": KEY, "top_k": 2}).json()
    assert result["total_reviews"] == 15
    assert result["rated_reviews"] == 14
    assert result["raw_rating"] == 4.5
    assert result["rating_distribution"] == {"1.0": 1, "2.0": 1, "5.0": 12}
    assert result["trust_adjusted_rating"] is None and result["coverage"]["assessed_reviews"] == 0
    assert len(result["evidence"]) <= 2
    assert result["coverage"]["languages"]["hi"] == 1
    battery = next(a for a in result["aspects"] if a["name"] == "Battery life")
    assert battery["contradictory"]
    assert battery["counts"]["negative"] == 2
    all_rows = client.get("/api/v1/reviews", params={"product_key": KEY}).json()
    expected = {row["review_id"]: row["text"] for row in all_rows["reviews"]}
    for aspect in result["aspects"]:
        for item in aspect["evidence"]:
            assert all(quote in expected[item["review_id"]] for quote in item["quotes"])
    response = client.get("/api/v1/reviews", params={"product_key": KEY, "rating": 1, "language": "hi"})
    assert response.json()["total"] == 1


def test_idempotency_persistence_and_conflict(database):
    original = batch([{"text": "A review", "review_id": "id1", "verified_purchase": False}])
    with TestClient(create_app(database, api_key=""), base_url="http://localhost") as client:
        assert client.post("/api/v1/reviews", json=original).json()["inserted"] == 1
        before = client.post("/api/v1/analysis", json={"product_key": KEY}).json()
    with TestClient(create_app(database, api_key=""), base_url="http://localhost") as client:
        second = client.post("/api/v1/reviews", json=original).json()
        assert second["duplicates"] == 1 and second["source_links_added"] == 0
        conflicting = batch([{"text": "changed", "review_id": "id1"}, {"text": "new", "review_id": "id2"}])
        assert client.post("/api/v1/reviews", json=conflicting).status_code == 409
        after = client.post("/api/v1/analysis", json={"product_key": KEY}).json()
        assert after["dataset_version"] == before["dataset_version"]
        assert after["status"] == "insufficient_data" and after["total_reviews"] == 1


def test_concurrent_idempotency(client):
    payload = batch([{"text": "Repeated import over concurrently submitted batches.", "review_id": "same"}])
    with ThreadPoolExecutor(max_workers=6) as pool:
        responses = list(pool.map(lambda _: client.post("/api/v1/reviews", json=payload), range(6)))
    assert [response.status_code for response in responses] == [200] * 6
    assert sum(response.json()["inserted"] for response in responses) == 1
    assert sum(response.json()["source_links_added"] for response in responses) == 1


def test_product_isolation_and_comparison(client):
    assert client.post("/api/v1/reviews", json=batch([{"text": "A private matching battery comment."}])).is_success
    variant = {**PRODUCT, "market": "in"}
    other = "amazon:in:B000000001"
    assert client.post("/api/v1/reviews", json=batch([{"text": "Only sound quality commentary."}], variant)).is_success
    response = client.post("/api/v1/answer", json={"product_key": other, "question": "How is its battery?"})
    assert response.json()["status"] == "no_relevant_evidence"
    compared = client.post("/api/v1/compare", json={"product_keys": [KEY, other]}).json()
    assert compared["identity_resolution"] == "separate_variants"
    assert [product["product"]["product_key"] for product in compared["products"]] == [KEY, other]


def test_temporal_history_and_pseudonyms(client):
    older = {"text": "Earlier observation", "reviewer_id": "private-a", "timestamp": "2025-04-01T10:00:00Z"}
    newer = {"text": "Later observation", "reviewer_id": "private-a", "timestamp": "2025-04-02T10:00:00Z"}
    missing = {"text": "Review without a timestamp", "reviewer_id": "private-a"}
    variants = [{**PRODUCT, "identifier": "B000000002"}, {**PRODUCT, "market": "in"}]
    for product, review in [(PRODUCT, newer), (variants[0], older), (variants[1], older)]:
        assert client.post("/api/v1/reviews", json=batch([review], product)).is_success
    assert client.post("/api/v1/reviews", json=batch([missing])).is_success
    data = client.post("/api/v1/analysis", json={"product_key": KEY}).json()
    assert len(data["graph"]["edges"]) == 2
    assert "private-a" not in str(data)
    records = client.get("/api/v1/reviews", params={"product_key": KEY}).json()["reviews"]
    row = next(r for r in records if r["text"] == newer["text"])
    assert row["observations"]["prior_other_products_in_corpus"] == 1
    assert row["observations"]["prior_reviews_within_24h_in_corpus"] == 1
    row = next(r for r in records if r["text"] == missing["text"])
    assert row["observations"]["prior_other_products_in_corpus"] is None
    assert row["risk"] == {"status": "unassessed", "probability": None}


def test_upload_and_validation(client):
    opts = {"platform": "manual", "market": "qa", "identifier": "sku", "source_name": "Review upload",
            "file_format": "csv"}
    headers = {"X-Review-Upload": "1"}
    uploaded = client.post("/api/v1/uploads", params=opts, headers=headers,
                           content=b'text,rating,verified_purchase\n"Text, here",4,\n')
    assert uploaded.json()["inserted"] == 1
    assert client.post("/api/v1/uploads", params=opts, headers=headers, content=b"text,rating\nTest,9\n").status_code == 422
    assert client.post("/api/v1/uploads", params=opts, headers=headers, content=b"\x81").status_code == 422
    assert client.post("/api/v1/uploads", params=opts, content=b"text\nReview\n").status_code == 415
    string = "sensitive review content"
    invalid = batch([{"text": string, "timestamp": "2025-01-01T10:00:00"}])
    response = client.post("/api/v1/reviews", json=invalid)
    assert response.status_code == 422 and string not in response.text
    assert client.post("/api/v1/reviews", content=b"a" * (MAX_BODY_BYTES + 1)).status_code == 413


def test_browser_capture_validation(client):
    source = {"kind": "browser_visible", "name": "amazon.com", "url": "https://www.amazon.com/dp/B000000001"}
    review = {"text": "Review from a capture fixture.", "review_id": "R123", "url":
              "https://www.amazon.com/gp/customer-reviews/R123"}
    assert client.post("/api/v1/reviews", json=batch([review], source=source)).is_success
    invalid = {**source, "url": "https://www.amazon.com/dp/B000000002"}
    assert client.post("/api/v1/reviews", json=batch([review], source=invalid)).status_code == 422
    assert client.post("/api/v1/reviews", json=batch([{**review, "reviewer_id": "real-name"}], source=source)).status_code == 422
    assert client.post("/api/v1/reviews", json=batch([{**review, "url": "http://127.0.0.1"}], source=source)).status_code == 422


def test_cors_and_auth(database, monkeypatch):
    monkeypatch.setenv("REVIEW_CORS_ORIGINS", "https://example.test")
    with TestClient(create_app(database, api_key="fixture-secret-key"), base_url="http://localhost") as client:
        denied = client.get("/api/v1/products", headers={"Origin": "https://elsewhere.test"})
        assert denied.status_code == 401 and "access-control-allow-origin" not in denied.headers
        result = client.get("/api/v1/products", headers={"Origin": "https://example.test",
                                                         "Authorization": "Bearer fixture-secret-key"})
        assert result.status_code == 200
        assert result.headers["access-control-allow-origin"] == "https://example.test"
        assert result.headers["cache-control"] == "no-store"
        assert "frame-ancestors 'none'" in result.headers["Content-Security-Policy"]


def test_timestamp_and_variant_validation():
    assert Product(platform="amazon", market="COM", identifier="b000000001").key == KEY
    assert Product(platform="flipkart", market="in", identifier="mobxyz123").key == "flipkart:in:MOBXYZ123"


def test_durable_jobs_and_schema_migration(database, monkeypatch):
    with TestClient(create_app(database, api_key=""), base_url="http://localhost") as client:
        assert client.post("/api/v1/reviews", json=batch([{"text": "Battery works well."}])).is_success
        job = client.post("/api/v1/jobs", json={"product_key": KEY})
        assert job.status_code == 202
        identity = job.json()["id"]
        deadline = monotonic() + 4
        while monotonic() < deadline:
            data = client.get(f"/api/v1/jobs/{identity}").json()
            if data["status"] == "complete":
                break
            sleep(.03)
        assert data["status"] == "complete" and data["result"]["total_reviews"] == 1
    monkeypatch.setenv("REVIEW_AUTO_MIGRATE", "0")
    with TestClient(create_app(database, api_key=""), base_url="http://localhost") as client:
        job = client.get(f"/api/v1/jobs/{identity}").json()
        assert job["status"] == "complete" and job["result"]["product"]["product_key"] == KEY
        assert client.post(f"/api/v1/jobs/{identity}/cancel").json()["status"] == "complete"


def test_workspace_and_openapi_without_external_assets(client):
    assert client.get("/").status_code == 200
    assert '/assets/apidocs.js' in client.get("/docs").text
    assert "/api/v1/jobs" in client.get("/openapi.json").json()["paths"]
    assert client.get("/api/v1/products", headers={"Host": "unexpected.example"}).status_code == 400


def test_product_search_order_and_literal_wildcards(client):
    first = {"platform": "manual", "market": "local", "identifier": "a", "title": "Studio speaker"}
    second = {"platform": "manual", "market": "local", "identifier": "b", "title": "Studio 100% speaker"}
    assert client.post("/api/v1/reviews", json=batch([{"text": "Sound is clear"}], first)).is_success
    assert client.post("/api/v1/reviews", json=batch(
        [{"text": "Sound is clear"}, {"text": "Bass is too loud"}], second)).is_success
    most = client.get("/api/v1/products", params={"q": "STUDIO", "order": "coverage", "limit": 1}).json()
    assert [item["identifier"] for item in most] == ["b"]
    other = client.get("/api/v1/products", params={"q": "studio", "order": "coverage", "offset": 1}).json()
    assert [item["identifier"] for item in other] == ["a"]
    literal = client.get("/api/v1/products", params={"q": "%"}).json()
    assert [item["identifier"] for item in literal] == ["b"]


def test_question_findings_use_full_corpus_and_open_exact_citations(client):
    rows = [{"text": "The battery is excellent.", "rating": 5},
            {"text": "The battery is poor.", "rating": 1},
            {"text": "Battery life is good.", "rating": 4},
            {"text": "Sound is excellent.", "rating": 5}]
    assert client.post("/api/v1/reviews", json=batch(rows)).is_success
    answer = client.post("/api/v1/answer", json={"product_key": KEY, "question": "How is the battery?", "top_k": 1})
    data = answer.json()
    assert len(data["evidence"]) == 1
    finding, = data["aspect_findings"]
    assert finding["aspect"] == "Battery life" and finding["review_count"] == 3
    assert finding["counts"]["positive"] == 2 and finding["counts"]["negative"] == 1
    for item in finding["evidence"]:
        resolved = client.get("/api/v1/reviews", params={"product_key": KEY, "review_id": item["review_id"]}).json()
        assert resolved["total"] == 1
        assert item["quotes"][0] in resolved["reviews"][0]["text"]

def test_shopping_intent_and_evidence(client):
    intent = client.post("/api/v1/shopping/intent", json={
        "text": "I need headphones for studying in a noisy hostel, prefer comfort, under ₹5k."
    }).json()
    assert intent["category"] == "Headphones"
    assert intent["use_cases"] == ["Studying"]
    assert intent["budget"] == {"currency": "INR", "amount": 5000, "qualifier": "maximum"}
    priorities = {entry["aspect"]: entry for entry in intent["priorities"]}
    assert priorities["Noise isolation"]["required"] is True
    assert priorities["Comfort"]["required"] is False
    rows = [
        {"text": "After 4 months the noise isolation was poor. Never blocked chatter.", "rating": 2,
         "media_types": ["image"], "published_date": "2025-04-10", "language": "en"},
        {"text": "Noise cancellation is excellent for hostel study and quiet conversations.", "rating": 5,
         "verified_purchase": True, "language": "en"},
        {"text": "The ANC is good for library conversations near my desk.", "rating": 4},
        {"text": "The bass sounds fine in the garden.", "rating": 5},
    ]
    assert client.post("/api/v1/reviews", json=batch(rows)).is_success
    payload = {"product_key": KEY, "priorities": [priorities["Noise isolation"]], "limit": 2}
    result = client.post("/api/v1/shopping/discover", json=payload).json()
    assert result["plan"][0]["status"] == "mixed_evidence"
    assert result["suitability"]["verdict"] == "required_priority_concerns"
    assert result["reported_usage"] == {"90_days_or_more": 1}
    assert any(review["critical"] for review in result["reviews"])
    assert all(review["risk"]["probability"] is None for review in result["reviews"])
    assert all(any(review["quote"] in source["text"] for source in rows) for review in result["reviews"])
    filtered = client.post("/api/v1/shopping/discover", json={
        **payload, "opinion": "critical", "media_only": True, "long_term_only": True,
        "published_since": "2025-04-01", "language": "en",
    }).json()
    assert filtered["ranked_distinct"] == 1 and filtered["reviews"][0]["rating"] == 2
    assert client.post("/api/v1/shopping/discover", json={**payload, "product_key": "amazon:in:B000000001"}).status_code == 404
    assert client.post("/api/v1/shopping/discover", json={**payload, "priorities": [
        {"aspect": "Unsupported claim", "weight": 1}]}).status_code == 422
    insufficient = client.post("/api/v1/shopping/discover", json={
        **payload, "priorities": [{"aspect": "Camera", "weight": 5, "required": True}]}).json()
    assert insufficient["status"] == "insufficient_evidence" and insufficient["reviews"] == []
    assert insufficient["suitability"]["verdict"] == "insufficient_evidence"


def test_browser_metadata_enriches_existing_review(client):
    source = {"kind": "browser_visible", "name": "amazon.com", "url": "https://www.amazon.com/dp/B000000001"}
    row = {"review_id": "R123", "text": "Battery life is excellent.", "rating": 4}
    assert client.post("/api/v1/reviews", json=batch([row], source=source)).json()["inserted"] == 1
    source = {**source, "page_number": 2, "reported_review_total": 110}
    enriched = {**row, "published_date": "2025-04-10", "title": "Battery check", "media_types": ["image"]}
    result = client.post("/api/v1/reviews", json=batch([enriched], source=source)).json()
    assert result["inserted"] == 0 and result["source_links_added"] == 1
    review = client.get("/api/v1/reviews", params={"product_key": KEY}).json()["reviews"][0]
    assert review["published_date"] == "2025-04-10" and review["timestamp"] is None
    assert review["title"] == "Battery check" and review["media_types"] == ["image"]
    assert client.post("/api/v1/analysis", json={"product_key": KEY}).json()["timeline"][0]["date"] == "2025-04-10"

@pytest.mark.parametrize(("review_text", "reported"), [
    ("Paid extra for a warranty for 2 years.", None),
    ("The seller said the battery would work for 6 months.", None),
    ("It was delivered after 4 months.", None),
    ("डिलिवरी ३ महीने के बाद हुई।", None),
    ("After 4 months, the battery was poor.", {"reported": "After 4 months", "approximate_days": 120}),
    ("It arrived after 3 weeks. I used it for 5 months.", {"reported": "used it for 5 months", "approximate_days": 150}),
    ("बॅटरी वापरली ३ महिने पासून आणि काम चांगले.", {"reported": "३ महिने पासून", "approximate_days": 90}),
    ("मी ३ महिन्यांपासून बॅटरी वापरतो.", {"reported": "३ महिन्यांपासून", "approximate_days": 90}),
])
def test_reported_duration_distinguishes_product_use_from_waiting(review_text, reported):
    from src.intelligence.shopping import duration_report

    assert duration_report(review_text) == reported
