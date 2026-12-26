"""Pydantic schemas: request/response validation for the API."""
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class Approach(str, Enum):
    direct = "direct"  # Approach 1: CLIP image/text embeddings vs product IMAGE embeddings
    caption = "caption"  # Approach 2: Gemini caption -> text embedding vs product TEXT embeddings
    hybrid = "hybrid"  # text only: Reciprocal Rank Fusion of CLIP-text and BGE results
    # Shopper default, chosen from the evaluation: photos -> direct (CLIP + colour re-rank),
    # text -> hybrid (most robust across catalogue wording AND natural shopper wording).
    auto = "auto"


class Filters(BaseModel):
    min_price: float | None = Field(None, ge=0)
    max_price: float | None = Field(None, ge=0)
    category: str | None = None
    brand: str | None = None
    gender: str | None = None
    colour: str | None = None
    size: str | None = None
    material: str | None = None

    def merged_with(self, other: "Filters") -> "Filters":
        """Fill empty fields of self from other (explicit UI filters win over LLM-parsed ones)."""
        data = other.model_dump()
        data.update({k: v for k, v in self.model_dump().items() if v not in (None, "")})
        return Filters(**data)

    def is_empty(self) -> bool:
        return all(v in (None, "") for v in self.model_dump().values())


class ProductBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=300)
    description: str = ""
    category: str
    master_category: str | None = None
    gender: str | None = None
    colour: str | None = None
    brand: str | None = None
    material: str | None = None
    sizes: list[str] = []
    season: str | None = None
    usage: str | None = None
    price: float = Field(..., ge=0)
    mrp: float | None = Field(None, ge=0)
    fit: str | None = None
    pattern: str | None = None
    sleeve: str | None = None


class ProductCreate(ProductBase):
    pass


class ProductUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    category: str | None = None
    gender: str | None = None
    colour: str | None = None
    brand: str | None = None
    material: str | None = None
    sizes: list[str] | None = None
    price: float | None = Field(None, ge=0)


class ProductOut(ProductBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    image_url: str
    price_is_synthetic: bool
    sizes_are_synthetic: bool


class SearchResult(BaseModel):
    rank: int
    similarity: float
    product: ProductOut
    explanation: str | None = None


class ParsedQuery(BaseModel):
    """Structured output of LLM query understanding (Module 1)."""

    search_text: str = ""  # the descriptive part of the query, used for embedding
    category: str | None = None
    colour: str | None = None
    brand: str | None = None
    gender: str | None = None
    material: str | None = None
    fit: str | None = None
    style: str | None = None
    min_price: float | None = None
    max_price: float | None = None
    wants_cheaper: bool = False  # "cheaper", "more affordable", ... without a number


class SearchResponse(BaseModel):
    approach: Approach
    query_text: str | None = None
    caption: str | None = None  # Approach 2: what Gemini saw in the uploaded image
    detected: dict | None = None  # photo search: CLIP's best guess of colour family + category
    parsed_query: ParsedQuery | None = None
    applied_filters: Filters
    results: list[SearchResult]
    latency_ms: dict[str, float]
    notes: list[str] = []


class TextSearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=500)
    approach: Approach = Approach.auto
    filters: Filters = Filters()
    top_k: int = Field(10, ge=1, le=50)
    use_llm: bool = True
    explain: bool = False


class SimilarRequest(BaseModel):
    product_id: int
    approach: Approach = Approach.direct  # "looks like this" -> image embeddings
    cheaper: bool = True
    filters: Filters = Filters()
    top_k: int = Field(10, ge=1, le=50)
    explain: bool = False


class ExplainRequest(BaseModel):
    """Explanations are fetched after results render, so search itself stays fast."""
    query: str = Field(..., min_length=1, max_length=600)
    product_ids: list[int] = Field(..., min_length=1, max_length=20)
    reference_price: float | None = None


class ExplainResponse(BaseModel):
    explanations: dict[int, str]

