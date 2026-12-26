"""Search endpoints: image, text, combined, similar-but-cheaper, side-by-side compare."""
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import filters_form, read_image
from app.database.db import get_db
from app.models.schemas import (
    Approach, ExplainRequest, ExplainResponse, Filters, SearchResponse, SimilarRequest, TextSearchRequest,
)
from app.services.search_service import SearchError, SearchService

router = APIRouter(prefix="/api/search", tags=["search"])


def _run(fn):
    try:
        return fn()
    except SearchError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc


@router.post("/image", response_model=SearchResponse)
async def search_image(
    image: UploadFile = File(...), approach: Approach = Form(Approach.auto),
    top_k: int = Form(10, ge=1, le=50), explain: bool = Form(False),
    filters: Filters = Depends(filters_form), db: Session = Depends(get_db),
):
    img, data, mime = await read_image(image)
    svc = SearchService(db)
    return _run(lambda: svc.search(approach=approach, image=img, image_bytes=data, mime_type=mime,
                                   filters=filters, top_k=top_k, explain=explain))


@router.post("/text", response_model=SearchResponse)
def search_text(req: TextSearchRequest, db: Session = Depends(get_db)):
    svc = SearchService(db)
    return _run(lambda: svc.search(approach=req.approach, text=req.query, filters=req.filters,
                                   top_k=req.top_k, use_llm=req.use_llm, explain=req.explain))


@router.post("/combined", response_model=SearchResponse)
async def search_combined(
    image: UploadFile = File(...), query: str = Form(..., min_length=1, max_length=500),
    approach: Approach = Form(Approach.auto), image_weight: float = Form(0.6, ge=0, le=1),
    top_k: int = Form(10, ge=1, le=50), use_llm: bool = Form(True), explain: bool = Form(False),
    filters: Filters = Depends(filters_form), db: Session = Depends(get_db),
):
    img, data, mime = await read_image(image)
    svc = SearchService(db)
    return _run(lambda: svc.search(approach=approach, image=img, image_bytes=data, mime_type=mime, text=query,
                                   filters=filters, top_k=top_k, use_llm=use_llm, explain=explain,
                                   image_weight=image_weight))


@router.post("/similar", response_model=SearchResponse)
def search_similar(req: SimilarRequest, db: Session = Depends(get_db)):
    """Stretch goal: products similar to a catalogue item, optionally cheaper."""
    svc = SearchService(db)
    return _run(lambda: svc.similar_to_product(product_id=req.product_id, approach=req.approach,
                                               cheaper=req.cheaper, filters=req.filters, top_k=req.top_k,
                                               explain=req.explain))


@router.post("/compare", response_model=dict[str, SearchResponse])
async def search_compare(
    image: UploadFile | None = File(None), query: str | None = Form(None),
    image_weight: float = Form(0.6, ge=0, le=1), top_k: int = Form(10, ge=1, le=50),
    use_llm: bool = Form(True), filters: Filters = Depends(filters_form), db: Session = Depends(get_db),
):
    """Run the same query through BOTH approaches for a side-by-side comparison."""
    img = data = None
    mime = "image/jpeg"
    if image is not None and image.filename:
        img, data, mime = await read_image(image)
    svc = SearchService(db)
    out = {}
    for approach in (Approach.direct, Approach.caption):
        out[approach.value] = _run(lambda a=approach: svc.search(
            approach=a, image=img, image_bytes=data, mime_type=mime, text=query, filters=filters,
            top_k=top_k, use_llm=use_llm, image_weight=image_weight))
    return out


@router.post("/explain", response_model=ExplainResponse)
def explain(req: ExplainRequest, db: Session = Depends(get_db)):
    """Grounded 'why this matches' text for products the shopper is looking at."""
    svc = SearchService(db)
    return ExplainResponse(explanations=_run(
        lambda: svc.explain_products(req.query, req.product_ids, req.reference_price)))


@router.post("/explain/photo", response_model=ExplainResponse)
async def explain_photo(
    image: UploadFile = File(...), product_ids: str = Form(..., description="Comma-separated product ids"),
    query: str | None = Form(None, max_length=500), db: Session = Depends(get_db),
):
    """Like /explain, but for photo searches: Gemini first describes the photo so the
    explanations can refer to what the shopper actually showed us."""
    try:
        ids = [int(x) for x in product_ids.split(",") if x.strip()][:20]
    except ValueError as exc:
        raise HTTPException(422, "product_ids must be comma-separated integers") from exc
    if not ids:
        raise HTTPException(422, "product_ids is empty")
    _, data, mime = await read_image(image)
    svc = SearchService(db)

    def run():
        try:
            caption = svc.llm.caption_image(data, mime)
        except Exception as exc:  # LLMUnavailable
            raise SearchError(f"Explanations unavailable: {exc}", 503) from exc
        desc = f"a photo of: {caption}" + (f" plus the text '{query}'" if query else "")
        return svc.explain_products(desc, ids)

    return ExplainResponse(explanations=_run(run))
