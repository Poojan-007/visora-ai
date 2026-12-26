"""API integration + retrieval tests against the real ingested catalogue.

These use the real CLIP/BGE models and ChromaDB index (no mocks). Tests that
need Gemini are skipped when no API key is configured.
"""
import io

import pytest
from PIL import Image

from app.services.llm_service import get_llm_service

needs_gemini = pytest.mark.skipif(not get_llm_service().available, reason="GEMINI_API_KEY not configured")


def test_health(client):
    body = client.get("/api/health").json()
    assert body["status"] == "ok"


def test_filter_options(client, indexed):
    body = client.get("/api/filters/options").json()
    assert "Tshirts" in [o["value"] for o in body["category"]]
    assert all(o["count"] > 0 for o in body["colour"])
    assert body["price_range"][0] < body["price_range"][1]


def test_filter_options_are_faceted_by_category(client, indexed):
    """Choosing T-shirts must not offer shoe sizes; choosing shoes must not offer S/M/L."""
    tees = client.get("/api/filters/options", params={"category": "Tshirts"}).json()
    shoes = client.get("/api/filters/options", params={"category": "Sports Shoes"}).json()
    tee_sizes = {o["value"] for o in tees["size"]}
    shoe_sizes = {o["value"] for o in shoes["size"]}
    assert "M" in tee_sizes and not any(s.startswith("EURO") for s in tee_sizes)
    assert any(s.startswith("EURO") for s in shoe_sizes) and "M" not in shoe_sizes
    assert tees["total"] < client.get("/api/filters/options").json()["total"]


def test_products_pagination_and_404(client, indexed):
    page = client.get("/api/products", params={"page_size": 5}).json()
    assert len(page["items"]) == 5 and page["total"] > 5
    assert client.get("/api/products/999999999").status_code == 404


def test_text_search_direct_returns_matching_category(client, indexed):
    r = client.post("/api/search/text", json={"query": "blue denim jeans", "approach": "direct", "use_llm": False})
    assert r.status_code == 200
    results = r.json()["results"]
    assert len(results) == 10
    sims = [x["similarity"] for x in results]
    assert sims == sorted(sims, reverse=True)  # ranked by similarity
    assert sum(x["product"]["category"] == "Jeans" for x in results) >= 7


def test_text_search_caption_pipeline(client, indexed):
    r = client.post("/api/search/text", json={"query": "white sports shoes", "approach": "caption", "use_llm": False})
    results = r.json()["results"]
    assert sum(x["product"]["category"] == "Sports Shoes" for x in results) >= 7


def test_filters_are_enforced(client, indexed):
    body = {"query": "t-shirt", "use_llm": False, "filters": {"max_price": 600, "gender": "Women"}}
    results = client.post("/api/search/text", json=body).json()["results"]
    assert results, "expected some cheap women's items"
    assert all(x["product"]["price"] <= 600 and x["product"]["gender"] == "Women" for x in results)


def test_image_search_finds_itself_first(client, indexed):
    """A catalogue product's own photo must be its nearest neighbour (sanity check of the index)."""
    p = client.get("/api/products", params={"page_size": 1, "category": "Jackets"}).json()["items"][0]
    img = client.get(p["image_url"]).content
    r = client.post("/api/search/image", files={"image": ("q.jpg", img, "image/jpeg")}, data={"approach": "direct"})
    assert r.status_code == 200
    assert r.json()["results"][0]["product"]["id"] == p["id"]


def test_invalid_upload_rejected(client):
    r = client.post("/api/search/image", files={"image": ("x.jpg", b"nope", "image/jpeg")})
    assert r.status_code == 400


def test_empty_text_query_rejected(client):
    assert client.post("/api/search/text", json={"query": ""}).status_code == 422


def test_similar_cheaper_respects_price(client, indexed):
    items = client.get("/api/products", params={"category": "Jackets", "page_size": 50}).json()["items"]
    ref = max(items, key=lambda p: p["price"])
    r = client.post("/api/search/similar", json={"product_id": ref["id"], "cheaper": True})
    results = r.json()["results"]
    assert results
    assert all(x["product"]["price"] < ref["price"] for x in results)
    assert ref["id"] not in [x["product"]["id"] for x in results]


from app.config import get_settings  # noqa: E402

ADMIN = {"X-Admin-Token": get_settings().admin_token or ""}


def test_writes_require_admin_key(client, indexed):
    assert client.delete("/api/products/1").status_code in (401, 403)
    assert client.put("/api/products/1", json={"price": 1}).status_code in (401, 403)
    assert client.post("/api/evaluate", json={}).status_code in (401, 403)
    bad = {"X-Admin-Token": "wrong"}
    assert client.delete("/api/products/1", headers=bad).status_code in (401, 403)


@pytest.mark.skipif(not get_settings().admin_token, reason="ADMIN_TOKEN not configured")
def test_product_crud_keeps_index_in_sync(client, indexed):
    buf = io.BytesIO()
    Image.new("RGB", (120, 160), (20, 120, 110)).save(buf, format="JPEG")
    data = '{"name":"Pytest Men Teal Hoodie","category":"Sweatshirts","colour":"Teal","gender":"Men","price":1499}'
    created = client.post("/api/products", data={"data": data}, files={"image": ("h.jpg", buf.getvalue(), "image/jpeg")},
                          headers=ADMIN)
    assert created.status_code == 201
    pid = created.json()["id"]
    try:
        assert client.put(f"/api/products/{pid}", json={"price": 999}, headers=ADMIN).json()["price"] == 999
        hits = client.post("/api/search/text", json={"query": "Pytest teal hoodie", "approach": "caption",
                                                     "use_llm": False, "filters": {"max_price": 1000}}).json()
        assert pid in [x["product"]["id"] for x in hits["results"]]
    finally:
        assert client.delete(f"/api/products/{pid}", headers=ADMIN).status_code == 204
    assert client.get(f"/api/products/{pid}").status_code == 404


@needs_gemini
def test_llm_query_understanding_extracts_filters(client, indexed):
    r = client.post("/api/search/text", json={"query": "black t-shirt for men under 1000"})
    body = r.json()
    f = body["applied_filters"]
    assert f["max_price"] == 1000 and f["colour"] == "Black" and f["category"] == "Tshirts"
    assert all(x["product"]["price"] <= 1000 for x in body["results"])


def test_photo_search_respects_colour(client, indexed):
    """Regression: a black T-shirt photo should return mostly black(ish) T-shirts,
    not white ones shot in the same style (colour-aware re-ranking)."""
    # A PLAIN black tee: printed ones can legitimately read as "multicoloured".
    items = client.get("/api/products", params={"category": "Tshirts", "colour": "Black", "q": "Solid",
                                                "page_size": 5}).json()["items"]
    assert items, "need a plain black T-shirt in the catalogue"
    img = client.get(items[0]["image_url"]).content
    body = client.post("/api/search/image", files={"image": ("q.jpg", img, "image/jpeg")}).json()
    assert body["detected"]["colour"] == "black"
    colours = [r["product"]["colour"] for r in body["results"]]
    assert sum(c in {"Black", "Charcoal", "Grey", "Navy Blue"} for c in colours) >= 8, colours
