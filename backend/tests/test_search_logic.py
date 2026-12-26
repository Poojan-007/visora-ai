"""Search-pipeline logic: colour-aware re-ranking, filter relaxation, 'cheaper'
budget estimation, faceted options. Uses the real catalogue where needed."""
import pytest

from app.database.db import SessionLocal
from app.models.schemas import Filters
from app.retrieval.attributes import colour_match, family_of
from app.retrieval.vector_store import IMAGE_COLLECTION, TEXT_COLLECTION
from app.services.product_service import _size_key, facet_options
from app.services.search_service import SearchService, _Ctx


@pytest.fixture()
def svc(indexed):
    with SessionLocal() as db:
        yield SearchService(db)


# ---------- colour families ----------
def test_colour_families_group_shades():
    assert family_of("Charcoal") == family_of("Black") == "black"
    assert family_of("Navy Blue") == "navy" and family_of("Off White") == "white"
    assert family_of("Unknown Colour") is None


def test_colour_match_gives_partial_credit_to_neighbours():
    probs = {"navy": 1.0}
    assert colour_match(probs, "Navy Blue") == 1.0
    assert colour_match(probs, "Blue") == 0.5  # neighbour shade
    assert colour_match(probs, "Red") == 0.0
    assert colour_match(probs, None) == 0.0


# ---------- re-ranking ----------
def test_rerank_moves_colour_matches_up(svc):
    from app.models.product import Product

    white = svc.db.query(Product).filter(Product.colour == "White", Product.category == "Tshirts").first()
    black = svc.db.query(Product).filter(Product.colour == "Black", Product.category == "Tshirts").first()
    products = {white.id: white, black.id: black}
    detected = {"colour_probs": {"black": 1.0}, "category_probs": {"Tshirts": 1.0}}
    hits = [(white.id, 0.90), (black.id, 0.85)]  # raw CLIP prefers the white one
    svc.colour_boost, svc.category_boost = 0.25, 0.08
    assert [pid for pid, _ in svc._rerank(hits, detected, Filters(), products)] == [black.id, white.id]
    # an explicit colour filter switches the colour boost off -> raw order kept
    assert [pid for pid, _ in svc._rerank(hits, detected, Filters(colour="White"), products)] == [white.id, black.id]


# ---------- relaxation ----------
def test_relax_drops_llm_filters_but_never_explicit_ones(svc):
    from app.embeddings.text_embedder import get_text_embedder

    vec = get_text_embedder().embed(["gold jeans"])[0]
    impossible = Filters(category="Jeans", colour="Gold")  # no gold jeans exist
    ctx = _Ctx()
    def retrieve(f, c):
        return svc._retrieve(TEXT_COLLECTION, vec, f, 5, c)

    results, relaxed = svc._relax(retrieve, impossible, Filters(), ctx)
    assert results and relaxed.colour is None and relaxed.category == "Jeans"
    assert any("relaxed colour" in n for n in ctx.notes)

    # if the shopper chose the colour themselves, it must not be relaxed
    results, relaxed = svc._relax(retrieve, impossible, Filters(colour="Gold"), _Ctx())
    assert relaxed.colour == "Gold"


# ---------- 'cheaper' without a number ----------
def test_cheaper_budget_is_median_of_nearest_prices(svc):
    from app.embeddings.clip_embedder import get_clip_embedder

    vec = get_clip_embedder().embed_texts(["a leather jacket"])[0]
    neighbours = svc.store.query(IMAGE_COLLECTION, vec, 10, Filters())
    prices = sorted(p.price for p in svc._load([pid for pid, _ in neighbours]).values())
    expected = round((prices[4] + prices[5]) / 2)
    out = svc._estimate_cheaper_budget(IMAGE_COLLECTION, vec, Filters(), _Ctx())
    assert out.max_price == expected


# ---------- faceted options ----------
def test_size_sorting_is_human_friendly():
    sizes = ["XL", "EURO42", "S", "EURO9", "M", "XS", "EURO40"]
    assert sorted(sizes, key=_size_key) == ["XS", "S", "M", "XL", "EURO9", "EURO40", "EURO42"]


def test_facets_exclude_their_own_filter_so_you_can_switch(indexed):
    with SessionLocal() as db:
        f = facet_options(db, {"category": "Tshirts", "colour": "Black"})
    colours = {o["value"] for o in f["colour"]}
    assert "Black" in colours and len(colours) > 5  # other colours still offered
    assert all(o["count"] > 0 for o in f["size"])


def test_facet_price_range_follows_filters(indexed):
    with SessionLocal() as db:
        f = facet_options(db, {"min_price": 1000, "max_price": 2000})
    assert 1000 <= f["price_range"][0] <= f["price_range"][1] <= 2000


def test_hybrid_fuses_both_pipelines(svc):
    from app.models.schemas import Approach

    resp = svc.search(approach=Approach.hybrid, text="joggers for men", top_k=10, use_llm=False)
    assert resp.approach == Approach.hybrid and len(resp.results) == 10
    assert [r.rank for r in resp.results] == list(range(1, 11))
    sims = [r.similarity for r in resp.results]
    assert sims == sorted(sims, reverse=True) and 0 < sims[0] <= 1


def test_auto_uses_hybrid_for_text_and_direct_for_photos(svc):
    from PIL import Image

    from app.models.schemas import Approach

    assert svc.search(approach=Approach.auto, text="red dress", use_llm=False).approach == Approach.hybrid
    img = Image.new("RGB", (120, 160), "black")
    assert svc.search(approach=Approach.auto, image=img, image_bytes=b"x", use_llm=False).approach == Approach.direct
