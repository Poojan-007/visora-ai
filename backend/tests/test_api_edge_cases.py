"""API edge cases: bad input, limits, sorting, endpoints not covered elsewhere."""
import io

import pytest
from PIL import Image

from app.config import get_settings


def _jpeg(color="black", size=(120, 160), fmt="JPEG"):
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format=fmt)
    return buf.getvalue()


# ---------- input validation ----------
@pytest.mark.parametrize("body", [
    {"query": "x" * 501},                     # too long
    {"query": "shirt", "top_k": 0},           # out of range
    {"query": "shirt", "top_k": 51},
    {"query": "shirt", "approach": "magic"},  # unknown approach
    {"query": "shirt", "filters": {"max_price": -5}},
])
def test_text_search_rejects_bad_input(client, body):
    assert client.post("/api/search/text", json=body).status_code == 422


def test_combined_search_validates_image_weight(client, indexed):
    r = client.post("/api/search/combined", files={"image": ("a.jpg", _jpeg(), "image/jpeg")},
                    data={"query": "black tee", "image_weight": "2"})
    assert r.status_code == 422


def test_combined_search_works(client, indexed):
    r = client.post("/api/search/combined", files={"image": ("a.jpg", _jpeg(), "image/jpeg")},
                    data={"query": "t-shirt", "use_llm": "false", "top_k": "5"})
    assert r.status_code == 200 and len(r.json()["results"]) == 5
    assert r.json()["approach"] == "direct"  # auto mode picks CLIP when a photo is present


def test_form_filters_reject_non_numbers(client, indexed):
    r = client.post("/api/search/image", files={"image": ("a.jpg", _jpeg(), "image/jpeg")},
                    data={"max_price": "cheap"})
    assert r.status_code == 422


def test_gif_upload_is_unsupported_media_type(client):
    r = client.post("/api/search/image", files={"image": ("a.gif", _jpeg(fmt="GIF"), "image/gif")})
    assert r.status_code == 415


def test_oversized_upload_rejected(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_upload_mb", 0)
    r = client.post("/api/search/image", files={"image": ("a.jpg", _jpeg(), "image/jpeg")})
    assert r.status_code == 400 and "larger" in r.json()["detail"]


def test_explain_requires_product_ids(client):
    assert client.post("/api/search/explain", json={"query": "x", "product_ids": []}).status_code == 422


def test_explain_photo_rejects_bad_ids(client):
    r = client.post("/api/search/explain/photo", files={"image": ("a.jpg", _jpeg(), "image/jpeg")},
                    data={"product_ids": "1,abc"})
    assert r.status_code == 422


def test_similar_unknown_product_is_404(client, indexed):
    assert client.post("/api/search/similar", json={"product_id": 999999999}).status_code == 404


# ---------- auto approach ----------
def test_auto_approach_uses_hybrid_for_text(client, indexed):
    r = client.post("/api/search/text", json={"query": "red dress", "use_llm": False})
    assert r.json()["approach"] == "hybrid"


def test_compare_runs_both_approaches(client, indexed):
    r = client.post("/api/search/compare", data={"query": "white sneakers", "use_llm": "false"})
    body = r.json()
    assert r.status_code == 200 and set(body) == {"direct", "caption"}
    assert body["direct"]["results"] and body["caption"]["results"]


# ---------- browsing ----------
def test_browse_sorting_by_price(client, indexed):
    asc = [p["price"] for p in client.get("/api/products", params={"sort": "price_asc", "page_size": 20}).json()["items"]]
    desc = [p["price"] for p in client.get("/api/products", params={"sort": "price_desc", "page_size": 20}).json()["items"]]
    assert asc == sorted(asc) and desc == sorted(desc, reverse=True)
    assert client.get("/api/products", params={"sort": "random"}).status_code == 422


def test_browse_filters_combine(client, indexed):
    items = client.get("/api/products", params={"category": "Sports Shoes", "gender": "Men",
                                                "max_price": 3000, "page_size": 50}).json()["items"]
    assert items and all(p["category"] == "Sports Shoes" and p["gender"] == "Men" and p["price"] <= 3000
                         for p in items)


def test_browse_page_past_the_end_is_empty(client, indexed):
    body = client.get("/api/products", params={"page": 9999, "page_size": 24}).json()
    assert body["items"] == [] and body["total"] > 0


def test_browse_size_filter_matches_whole_size_only(client, indexed):
    # "L" must not match "XL" or "XXL"
    items = client.get("/api/products", params={"size": "L", "page_size": 50}).json()["items"]
    assert items and all("L" in p["sizes"] for p in items)


# ---------- evaluation + health ----------
def test_evaluation_results_are_readable(client):
    r = client.get("/api/evaluate/results")
    if r.status_code == 404:
        pytest.skip("no evaluation has been run yet")
    body = r.json()
    rows = {(s["approach"], s["type"]) for s in body["summary"]}
    required = {("direct", "image"), ("caption", "image"), ("direct", "text"), ("caption", "text"),
                ("bm25", "text"), ("histogram", "image")}  # both pipelines + non-AI baselines
    assert required <= rows
    assert all(s["num_valid"] >= 30 for s in body["summary"])  # project requirement: 30+ queries


def test_health_reports_ai_usage(client):
    body = client.get("/api/health").json()
    assert "ai_calls_today" in body and body["status"] == "ok"


# ---------- admin-disabled mode ----------
def test_writes_disabled_when_no_admin_token(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "admin_token", None)
    r = client.delete("/api/products/1", headers={"X-Admin-Token": "anything"})
    assert r.status_code == 403 and "disabled" in r.json()["detail"]
