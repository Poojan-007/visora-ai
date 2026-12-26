# Visora AI — Technical report

> **See it. Search it. Find it.**
> Intermediate AI Project · **Module 1: LLM Fundamentals + Module 2: RAG**

Visora AI is an AI-powered shopping search engine. Shoppers find fashion products by **uploading a photo**, **typing a description**, or **both**: for example, "find something like this jacket, but under ₹3,000". The core is a multimodal retrieval system built from CLIP embeddings and a ChromaDB vector database. Gemini handles the LLM work: understanding queries, captioning images and explaining results.

---

## Contents
1. [Problem statement](#1-problem-statement)
2. [Features](#2-features)
3. [System architecture](#3-system-architecture)
4. [Technology stack](#4-technology-stack)
5. [Module 1: LLM fundamentals used](#5-module-1-llm-fundamentals-used)
6. [Module 2: RAG architecture](#6-module-2-rag-architecture)
7. [The two search approaches](#7-the-two-search-approaches)
8. [Evaluation: Recall@10](#8-evaluation-recall10)
9. [Dataset](#9-dataset)
10. [Installation and running](#10-installation-and-running)
11. [API reference](#11-api-reference)
12. [Project structure](#12-project-structure)
13. [Testing](#13-testing)
14. [Security pass](#13a-security-for-a-public-deployment)
15. [Cost per request and response time](#15-cost-per-request-and-response-time)
16. [Failures, trade-offs and what didn't work](#16-failures-trade-offs-and-what-didnt-work)
17. [Limitations and future work](#17-limitations-and-future-work)

---

## 1. Problem statement: a real problem and a real user

**Who it's for.** Online shoppers, and small online stores that want visual search without building it themselves.

**The real situation.** Riya sees a black oversized T-shirt in an Instagram reel. She doesn't know the brand, and typing "black tshirt" into a shop gives her 1,000 results sorted by whatever the shop likes. What she actually has is **a screenshot** and a rough idea: *"like this, but under ₹1,000"*.

**Why ordinary search fails her**
- **Keyword search can't take a photo at all.**
- **It needs the shop's own words.** On this catalogue, keyword search (BM25) finds 81% of the right products when the query uses catalogue wording ("women's maroon jacket"), but only **8.5%** when it's phrased the way people talk ("burgundy windcheater for her"). See section 8.

**What Visora does for her.** She scans or uploads the photo, optionally types "under ₹1,000", and gets:
- black T-shirts that look like it, and colour actually counts, which plain image AI gets wrong;
- only items within her budget;
- one sentence per result saying why it matches;
- a "cheaper alternatives" row for anything she likes.

**What success looks like:** the right kind of product, in the right colour, inside her budget, in the first 10 results, with results back in well under a second.

## 2. Features

| Feature | What it does |
|---|---|
| **Image search** | Scan with the live camera, or upload a JPG/PNG, and get the most visually similar products |
| **Text search** | Natural language, e.g. *"brown leather jacket under ₹3,000"* |
| **Combined search** | Image plus instructions, with a configurable image/text weight |
| **Filters** | Price range, category, brand, gender, colour, size, material. They work with every search mode |
| **LLM query understanding** | Gemini turns free text into validated structured JSON filters |
| **AI captions** | Gemini describes the uploaded image (used by Approach 2) |
| **Grounded explanations** | A short "why this matches" for each result, using only real product data |
| **Auto approach** | Photos use Direct CLIP with colour-aware re-ranking; text uses **hybrid** search (CLIP + BGE fused with Reciprocal Rank Fusion), both chosen from the measured Recall@10 |
| **Approach comparison** (Lab) | Run the same query through both pipelines side by side, with latency |
| **Recall@10 evaluation** | 120 labelled queries (40 photo, 40 catalogue-wording, 40 natural-wording), 2 non-AI baselines, a dashboard and a CLI |
| **Similar but cheaper** (stretch goal) | A "Similar, cheaper" button on every product, plus "cheaper" understood in free text |
| **Product CRUD** | Adding, editing or deleting a product updates SQLite and the vector index together |

### Shopper experience vs Lab

The app at `http://localhost:5180` is built for **shoppers**, not demos:
- **One search bar.** Type, **scan with the live camera** (Google-Lens-style viewfinder: point, tap the shutter, and only the area inside the guides is searched), upload a photo or drag-and-drop, or combine a photo with text. Live camera needs HTTPS or localhost; elsewhere Scan falls back to the phone's own camera app. There's no "approach" to choose: **auto mode** sends photos to Direct CLIP (with colour-aware re-ranking) and text to hybrid search, because those measured best (section 8).
- **Browse by default.** Category chips, filters and price sorting over the whole catalogue.
- **Fast results.** Products appear first. The AI "why this matches" sentences load in afterwards (`/api/search/explain`), and for photo searches Gemini describes the photo first so explanations can refer to it.
- **Product view.** Sizes, details, **Cheaper alternatives** (similar look, lower price) and **Similar styles**.
- No similarity scores, latencies or model names are shown to shoppers.

The **Lab** (`http://localhost:5180/#lab`, not linked anywhere in the shop) holds the developer and course views: the Recall@10 evaluation dashboard, the side-by-side approach comparison, and a "search internals" page with the approach toggle, image weight, parsed query and latency breakdown.

## 3. System architecture

```mermaid
flowchart LR
    U([Shopper]) -->|photo / text / both| FE[React + Tailwind UI]
    FE -->|REST| API[FastAPI backend]

    subgraph M1[Module 1 · LLM: Gemini]
        QP[Query understanding<br/>text → JSON filters]
        CAP[Image captioning]
        EXP[Grounded explanations]
    end

    subgraph M2[Module 2 · RAG retrieval]
        CLIP[CLIP ViT-B/32<br/>image + text encoder]
        BGE[BGE-small<br/>text encoder]
        VDB[(ChromaDB<br/>product_images · product_texts)]
    end

    API --> QP
    API --> CAP
    API --> CLIP
    API --> BGE
    CLIP --> VDB
    BGE --> VDB
    VDB -->|top-k ids + similarity| API
    API --> DB[(SQLite<br/>product metadata)]
    API --> EXP
    API -->|ranked products + explanations| FE
```

**Search request lifecycle**

```mermaid
sequenceDiagram
    participant UI
    participant API as FastAPI
    participant LLM as Gemini
    participant EMB as CLIP / BGE
    participant VDB as ChromaDB
    participant DB as SQLite
    UI->>API: image + "similar but under ₹1,000"
    API->>LLM: parse query (JSON schema)
    LLM-->>API: {max_price: 1000, search_text: ...}
    alt Approach 1 (direct)
        API->>EMB: CLIP image vector + CLIP text vector, weighted sum
    else Approach 2 (caption)
        API->>LLM: caption the image
        API->>EMB: BGE vector of caption + text
    end
    API->>VDB: nearest neighbours WHERE price ≤ 1000
    VDB-->>API: product ids + cosine similarity
    API->>DB: load product records
    API->>LLM: explain matches (optional, grounded)
    API-->>UI: ranked results, filters applied, latency
```

## 4. Technology stack

| Component | Technology |
|---|---|
| Language | Python 3.12 (managed with `uv`) |
| Backend | FastAPI, Pydantic v2, Uvicorn |
| Frontend | React 18, Vite, Tailwind CSS |
| Image-text embeddings | **CLIP ViT-B/32** (`open_clip`, LAION-2B weights) |
| Text embeddings (Approach 2) | **BAAI/bge-small-en-v1.5** (sentence-transformers) |
| LLM / vision-language model | **Gemini** (`gemini-3.5-flash-lite`, with fallbacks) |
| Vector database | **ChromaDB** (persistent, cosine/HNSW) |
| Product database | SQLite through SQLAlchemy (switch to PostgreSQL by setting `DATABASE_URL`) |
| Image processing | Pillow |
| Tests | pytest, FastAPI TestClient |

Core search runs on **free, local, open-source models** (CLIP and BGE on the Apple-Silicon GPU through MPS). Gemini is only needed for the LLM features and for Approach 2's captions.

> CLIP is an **embedding model, not an LLM**: it maps images and text to vectors and never generates text.

## 5. Module 1: LLM fundamentals used

All prompts are in `backend/app/services/llm_service.py`.

1. **Query understanding with structured output.** Gemini receives the request plus the catalogue's allowed category, colour and gender values. It must answer in a Pydantic JSON schema (`ParsedQuery`) via `response_schema`. The output is validated a second time on our side, and values outside the catalogue vocabulary are dropped.
   `"black oversized cotton t-shirt for men under 1000"` →
   `{"search_text": "black oversized cotton t-shirt", "category": "Tshirts", "colour": "Black", "gender": "Men", "material": "cotton", "fit": "oversized", "max_price": 1000}`
2. **Hard vs soft constraints.** Category, colour, gender, brand and price become hard database filters. Material, fit and style are rarely recorded in the data, so they stay in `search_text` and only affect embedding similarity. Filters the user sets explicitly always override LLM-extracted ones. If the LLM filters match nothing, they're relaxed one at a time (colour, then brand, gender, category) and the UI says so.
3. **Vision-language captioning.** A tightly scoped prompt asks for a single sentence of 30 words or fewer covering type, colour, gender, fit, pattern and details, with no marketing language. Captions are cached by image hash, so repeated runs are reproducible and free.
4. **Grounded generation.** Explanations get only the retrieved products' metadata and are told never to invent attributes.
5. **Operational concerns.** Thinking is set to minimal, because these are simple tasks and thinking added more than 25 seconds of latency. There's a timeout, retries on 503/429 and a model fallback chain. Everything degrades gracefully when no API key is set.

## 6. Module 2: RAG architecture

Visora uses the **retrieval** half of RAG: instead of retrieving documents for an LLM to read, it retrieves products for the shopper, and the LLM adds query understanding before retrieval and explanations after.

- **Ingestion** (`scripts/ingest_dataset.py`): for each product, save the image, store its metadata in SQLite, compute a **CLIP image embedding** and a **BGE text embedding** of its description, then upsert both into ChromaDB together with the filterable metadata.
- **Embeddings**: 512-dimensional CLIP vectors and 384-dimensional BGE vectors, all L2-normalised, so cosine similarity equals the dot product.
- **Vector store** (`app/retrieval/vector_store.py`): two collections, `product_images` and `product_texts`, using the HNSW index with cosine distance.
- **Metadata filtering**: filters become a Chroma `where` clause (`$and`, `$gte`, `$lte`, `$eq`), so they're applied **during** the nearest-neighbour search rather than afterwards. That's why a filtered search still returns a full top 10.
- **Ranking**: always by similarity. In "similar but cheaper", price is a hard filter and similarity decides the order, so the results are never just the cheapest items.

## 7. The two search approaches

| | **Approach 1: Direct image-text retrieval** | **Approach 2: Generated-caption retrieval** |
|---|---|---|
| Image query | CLIP image vector | Gemini caption, then a BGE text vector |
| Text query | CLIP text vector (cross-modal) | BGE text vector |
| Image + text | `normalize(w·img + (1−w)·txt)`, w = 0.6 by default | caption + text, then a BGE vector |
| Compared against | product **image** embeddings | product **description** embeddings |
| Needs an LLM call | no | yes (captioning) |

The two pipelines are deliberately independent: different encoder, different collection, different representation of the product.

## 8. Evaluation: Recall@10

```
Recall@10 = (relevant products in the top 10) / (all relevant products for that query)
```

**Query set** (`evaluation/queries.json`, built by `scripts/build_eval_queries.py`)
- 40 **image queries**. Each is a photo of a product that is **not in the catalogue** (held out at ingestion), so a query can never retrieve itself.
- 40 **text queries in catalogue wording**, such as *"women's maroon jacket"*, one per group.
- 40 **natural-language queries** (`scripts/add_natural_queries.py`), such as *"need army green windcheater for him"* or *"taupe sneakers for men"*. They have the same groups and labels, rephrased with fixed synonym rules (hoodie → Sweatshirts, sneakers → Casual Shoes, burgundy → Maroon…), so they're reproducible and involve no LLM.
- **Ground truth**: a product is relevant when it has the **same category, colour and gender** as the query (for example Women / Maroon / Jackets). Only groups with 3 to 12 relevant products were used, so 100% recall is achievable.
- The same queries and labels are used for every method. LLM filters are switched off, except for the **"Full app"** row, which measures exactly what a user gets, Gemini query understanding included.

**Results** (measured 2026-12-26 · 4,659 products · 120 queries · every query valid, no errors)

*Baseline first: what does the AI add over classic, non-AI search?*

| Method | Photo queries | Text, catalogue wording | Text, natural wording |
|---|---|---|---|
| **Colour histogram** (non-AI baseline) | 11.0% | n/a | n/a |
| **BM25 keyword search** (non-AI baseline) | n/a | 81.4% | 8.5% |
| Approach 1: Direct CLIP, plain | 21.2% | 50.8% | 44.1% |
| Approach 1: Direct CLIP + colour-aware re-rank | **41.3%** | n/a | n/a |
| Approach 2: Caption-based (Gemini caption / BGE text) | 17.1% | **84.7%** | 29.8% |
| Hybrid (CLIP + BGE, Reciprocal Rank Fusion) | n/a | 81.2% | **47.4%** |
| **Full app** (auto mode + Gemini query understanding) | 41.3% | **98.3%** | **69.1%** |

Hit@10, MRR and latency for every row are in `evaluation/results.json` and on the Lab → Evaluation page.

*Before and after each improvement* (same queries, same labels):

| Change | Before | After |
|---|---|---|
| Photos: colour-aware re-ranking (fix for "black tee photo returns white tees") | 21.2% | **41.3%** |
| Photos: AI vs the non-AI colour-histogram baseline | 11.0% | **41.3%** (3.8×) |
| Natural-wording text: AI hybrid vs the BM25 baseline | 8.5% | **47.4%** (5.6×) |
| Natural-wording text: text default switched from BGE to hybrid | 29.8% | **47.4%** |
| Natural-wording text: Gemini query understanding on top | 47.4% | **69.1%** |
| Data: 60×80 px with generated metadata → 600×800 px with real metadata (right category in photo top-10) | 76.8% | **85.0%** |

Re-run any time with `python scripts/run_evaluation.py` or the **Lab → Evaluation** page (`http://localhost:5180/#lab`). Results are written to `evaluation/results.json`. Captions are cached by image hash, so re-runs give identical recall, and caption-image latency drops to milliseconds. The figure above is the uncached one that includes the Gemini call.

**Data upgrade in detail** (same products, same queries, same labels)

| | Recall@10 at 60×80 px, generated metadata | Recall@10 at 600×800 px, real metadata | Right **category** in image top-10, before → now |
|---|---|---|---|
| Direct CLIP · image | 24.2% | 21.2% | 76.8% → **85.0%** |
| Caption-based · image | 15.4% | 17.1% | 64.2% → **72.0%** |
| Direct CLIP · text | 53.2% | 50.8% | n/a |
| Caption-based · text | 88.3% | 84.7% | n/a |

The low-resolution run is kept in `evaluation/results_lowres_synthetic.json`.

**Colour-aware photo re-ranking**

*Problem.* Raw CLIP image similarity is dominated by **shape, garment type and photo style**, such as a plain product shot on a white background. Colour is a weaker signal, so a black T-shirt photo returned white and grey T-shirts photographed the same way.

*Fix* (`app/retrieval/attributes.py`, `SearchService._rerank`):
1. **Detect what the photo shows, using CLIP itself.** The image vector is compared with 196 prompts like *"a photo of a black t-shirt"* (13 colour families × 14 categories). The softmax gives a probability for each colour family and each category. It reuses the CLIP vector already computed for the search, so it costs about 10 ms and no API call.
2. **Re-rank the top 150 candidates** by `clip_similarity + 0.25 · colour_match + 0.08 · category_match`.
   - `colour_match` is the probability of the product's colour family, with half credit for neighbouring shades (navy↔blue, brown↔beige, charcoal↔grey…), because the detector's mistakes are mostly near-shades.
   - Filters the shopper set explicitly, like Colour = Red, switch the matching boost off.
3. The UI shows what was detected ("Showing black t-shirts and similar"), so the behaviour is transparent.

*Tuning* (`scripts/tune_photo_rerank.py`, 40 photo queries):

| colour boost | category boost | Recall@10 | top-10 in photo's colour family | top-10 in right category |
|---|---|---|---|---|
| 0 | 0 (plain CLIP) | 21.2% | 27.3% | 85.0% |
| 0.10 | 0.04 | 35.4% | 46.8% | 86.0% |
| **0.25** | **0.08** | **41.3%** | **55.5%** | 84.2% |
| 0.40 | 0.08 | 42.0% | 59.0% | 81.2% |
| 0.60 | 0.08 | 40.5% | 59.2% | 79.5% |

Gains plateau between 0.2 and 0.4. Because the boosts were tuned on the evaluation queries themselves, the setting was taken from the **middle of the plateau**, not its single best cell, to limit overfitting. Detector accuracy on these photos is 35/40 for category and 23/40 for exact colour family, and most of the misses are near-shades.

**What the numbers mean**
- **For image queries, direct CLIP with colour-aware re-ranking wins clearly**, roughly doubling plain CLIP's recall. Even without re-ranking it beats the caption pipeline on Recall@10 (21.2% vs 17.1%), Hit@10 and MRR, and is about 60 times faster. Comparing pixels to pixels keeps exact shade, silhouette and texture, while a caption compresses the image into a few words.
- **Sharper images mainly improved product-type accuracy.** 85% of direct CLIP's top-10 image results are now the right category, up from 77%, and 68% are the right category and gender, up from 61%. Strict recall barely moved because the labels also require the **exact catalogue colour name**: one of 37, e.g. "Mushroom Brown" vs "Brown" vs "Tan". Sharper photos show finer shade differences, which can push a same-type item of a neighbouring shade name above an exact-name match.
- **The caption pipeline gained the most from sharp images** (15.4% → 17.1%). Gemini can now read details like collars, prints and fabrics. It still loses colour precision through vocabulary mismatch: Gemini says "tan" where the dataset says "Mushroom Brown".
- **For text queries, the text pipeline wins** (84.7% vs 50.8%). Product texts contain the category, colour and gender words. The small drop since the upgrade comes from the long real descriptions, which dilute those keywords in the embedding.
- **The baselines show where AI earns its place.** For photos, the non-AI colour histogram manages 11.0%. For text in the catalogue's own words, BM25 is almost as good as the AI (81.4% vs 84.7%), because those queries share exact words with product text. As soon as queries use **natural wording**, BM25 collapses to 8.5% while embeddings understand that "hoodie" means sweatshirt.
- **The biggest surprise:** on natural wording **CLIP's text encoder beats BGE** (44.1% vs 29.8%), the reverse of catalogue wording. Neither pipeline wins everywhere, so the app fuses them (**hybrid**, Reciprocal Rank Fusion), which is the most robust: 81.2% and 47.4%.
- **Gemini query understanding adds the most** (47.4% → 69.1% on natural wording, 98.3% on catalogue wording) but costs about 4 s and money per search. See sections 15 and 16.
- **Conclusion:** the app's **auto mode** uses direct CLIP with colour-aware re-ranking for photos, and hybrid search plus Gemini query understanding for text, capped at 5 s.

**Label quality.** Labels come from the dataset's own attributes, not from hand-labelling every product. Open `evaluation/review.html` in a browser to check each image query against all its relevant products. Remove any wrong ids from `queries.json` and set `"verified": true` once checked. Queries with no valid labels are reported separately, never counted as 0 or 1.

## 9. Dataset

**Fashion Product Images Dataset**: Param Aggarwal, [Kaggle](https://www.kaggle.com/datasets/paramaggarwal/fashion-product-images-dataset), MIT licence. It contains about 44k Myntra product listings, of which **4,660** were sampled across 14 categories: T-shirts, shirts, tops, sweatshirts (the closest match to hoodies), sweaters, jackets, dresses, jeans, trousers, shorts, track pants, casual shoes (including sneakers), sports shoes and formal shoes.

Two copies of the dataset are combined:
- **Full Kaggle dataset (primary).** 1800×2400 photos, stored at 600×800, plus one JSON per product with **real** listed price and MRP, brand, sizes, fabric, fit, pattern, sleeve length and the product description. Only our products are kept, not the 25 GB archive:
  - `scripts/extract_kaggle_subset.py` extracts them from a downloaded archive.
  - `scripts/fetch_kaggle_assets.py` downloads them file by file, but is rate-limited by Kaggle.
- **Hugging Face mirror** [`ashraq/fashion-product-images-small`](https://huggingface.co/datasets/ashraq/fashion-product-images-small) (60×80 px). It's used for product selection, and as a fallback for any product missing from the Kaggle files. Fallback products get generated price and sizes, flagged `price_is_synthetic` and `sizes_are_synthetic`.

Current catalogue coverage:
- **Real prices and sizes:** 4,660 of 4,660, with 0 synthetic. Prices range from ₹74 to ₹12,990 as listed at the time, and 708 products are on sale with an MRP.
- **Real fabric:** 2,804 products (18 materials, e.g. Cotton, Linen, Denim, Leather, Wool).
- **Fit:** 1,552 products. Pattern and sleeve length are also recorded where the listing had them.

Licences for the dataset, models and libraries are listed in [`THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md).

Prices are historical Myntra listings (about 2011–2017). They're useful for search and filtering, not current shop prices.

## 10. Installation and running

**Requirements:** macOS/Linux, [`uv`](https://docs.astral.sh/uv/), about 3 GB of disk for models and data, and a Gemini API key (free at https://aistudio.google.com/apikey).

```bash
# 1. Python environment (Python 3.12) and dependencies, including Node.js for the frontend
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r backend/requirements.txt

# 2. Configuration: create .env with your Gemini key and an admin secret
printf 'GEMINI_API_KEY=your-key-here\nADMIN_TOKEN=any-long-random-secret\n' > .env
#    every other setting has a default in backend/app/config.py and can be overridden in .env

# 3. Build the catalogue
cd backend
#   a) optional but recommended: real high-res data from Kaggle (needs a token in ~/.kaggle/)
#      kaggle datasets download paramaggarwal/fashion-product-images-dataset -p ../datasets/raw/kaggle_full
#      ../.venv/bin/python scripts/extract_kaggle_subset.py --delete-zip
#   b) ingest (falls back to the small HF images and generated prices if step a was skipped)
../.venv/bin/python scripts/ingest_dataset.py
../.venv/bin/python scripts/build_eval_queries.py

# 4. Start the backend (port 8010)
../.venv/bin/uvicorn app.main:app --port 8010

# 5. In another terminal, start the frontend (port 5180), from the project root
cd frontend
PATH="../.venv/bin:$PATH" npm install
PATH="../.venv/bin:$PATH" npm run dev
```

Open **http://localhost:5180**. The API docs are at **http://localhost:8010/docs**.

Ports 8010 and 5180 were chosen to avoid clashing with other local projects on 8000 and 5173. For a quick test build, use `ingest_dataset.py --per-category-scale 0.1`.

## 11. API reference

Interactive Swagger docs are at `/docs`.

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/search/image` | multipart: `image`, `approach`, `top_k`, `explain`, filter fields |
| POST | `/api/search/text` | JSON: `query`, `approach`, `filters`, `use_llm`, `explain`, `top_k` |
| POST | `/api/search/combined` | multipart: `image`, `query`, `image_weight`, `approach`, filters… |
| POST | `/api/search/similar` | JSON: `product_id`, `cheaper`, `approach` (stretch goal) |
| POST | `/api/search/compare` | same query through both approaches |
| POST | `/api/search/explain` | JSON: `query`, `product_ids`, so explanations load after results |
| POST | `/api/search/explain/photo` | multipart: `image`, `product_ids`, `query`. Captions the photo, then explains |
| GET | `/api/products` | browse: `page`, `page_size`, `sort` (featured/price_asc/price_desc), `q`, and every filter |
| GET | `/api/products/{id}` | one product |
| POST | `/api/products` | multipart: `data` (JSON) + `image`, indexed automatically |
| PUT | `/api/products/{id}` | update fields; the description embedding is re-indexed |
| DELETE | `/api/products/{id}` | removes the product from SQLite and ChromaDB |
| GET | `/api/filters/options` | values for the filter dropdowns and the price range |
| POST | `/api/evaluate` | start a Recall@10 run (background) |
| GET | `/api/evaluate/status` | progress |
| GET | `/api/evaluate/results` | latest results |
| GET | `/api/health` | index size and whether Gemini is configured |

Every search response includes `parsed_query`, `caption`, `applied_filters`, `results[]` (rank, similarity, product, explanation), `latency_ms` broken down by stage, and `notes`.

## 12. Project structure

```
visora-ai/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app, CORS, static files, model warm-up
│   │   ├── config.py            # all settings from .env
│   │   ├── api/                 # search · products · evaluate routers
│   │   ├── models/              # SQLAlchemy tables + Pydantic schemas
│   │   ├── services/            # search pipeline, LLM (Gemini), products
│   │   ├── retrieval/           # ChromaDB vector store + filter translation
│   │   ├── embeddings/          # CLIP + BGE embedders
│   │   ├── evaluation/          # Recall@10 metrics + runner
│   │   ├── database/            # engine/session
│   │   └── utils/               # safe image upload handling
│   ├── scripts/                 # ingest, build eval queries, run eval, CLIP smoke test
│   ├── tests/                   # unit + API integration + retrieval tests
│   └── requirements.txt
├── frontend/src/                # React: ShopPage (shoppers) · pages/lab (evaluation, compare, internals)
├── datasets/images/             # product images (generated, git-ignored)
├── evaluation/                  # queries.json, query_images/, results.json, review.html
├── documentation/
└── README.md
```

## 13. Testing

```bash
./run_tests.sh        # everything: backend + frontend
# or individually
cd backend  && ../.venv/bin/python -m pytest -q
cd frontend && PATH="../.venv/bin:$PATH" npm test
```

**Backend: 82 tests (pytest).** These run against the **real** CLIP/BGE models, ChromaDB index and catalogue. Gemini is replaced by a clearly labelled fake client wherever the test is about *our* handling logic, so those tests are free and don't depend on the network.

| File | Covers |
|---|---|
| `test_metrics.py` | Recall@10 (including the worked example from the brief), Hit@10, MRR, undefined-label handling |
| `test_filters_and_images.py` | filter → Chroma `where` translation, explicit-over-LLM filter merging, upload validation |
| `test_api.py` | search in both pipelines, ranking order, filters enforced, an image finding itself, similar-but-cheaper, create→search→update→delete keeping the index in sync, colour-aware photo search, faceted options, Gemini query parsing (skipped without a key) |
| `test_api_edge_cases.py` | bad input (422), GIF upload (415), oversized upload, auto approach choice, compare endpoint, browse sorting/filters/pagination, whole-word size matching, evaluation results (30+ valid queries), admin-disabled mode |
| `test_search_logic.py` | colour families and neighbour credit, re-ranking (and that an explicit colour filter disables it), filter relaxation never dropping your own filters, "cheaper" median budget, size ordering, facet behaviour |
| `test_llm_service.py` | vocabulary validation of LLM output, invalid JSON, retry on 503, fallback on a retired model, all models failing, made-up ids dropped from explanations, caption cache, per-visitor and daily AI limits, CLI/admin exemption |
| `test_security.py` | rate limiter windows and recovery, daily cap, HTTP 429 with Retry-After, spoofed `X-Forwarded-For` ignored |

**Frontend: 24 tests (Vitest + React Testing Library).**
- Helpers: ₹ formatting, the "Showing …" summary, scanner viewfinder geometry, the API client (empty filters dropped, readable errors, admin header).
- Product card: price, MRP and % off, explanation, click.
- Filter panel: counts, size shown only after a category, clear-all.
- Search bar: empty search, Enter to search, GIF rejected, a photo searches immediately, Scan opens the camera.
- Camera scanner: the HTTPS fallback, blocked permission, closing with the button or Escape.

**Checking that the tests can fail.** Deliberately introducing two bugs made the suites fail: showing the size filter before a category is chosen, and an explicit colour filter no longer switching off the colour boost. Restoring the code made them pass again.

## 13a. Security for a public deployment

**Proof:** `backend/scripts/security_check.py` sends **24 real attacks** to a running server and writes the result to [`evaluation/security_report.md`](../evaluation/security_report.md). Locally, **24 of 24 were blocked**:
- unauthorised delete, edit and create, and starting the evaluation;
- search floods and a header-spoofing bypass;
- SQL injection and prompt injection asking for keys;
- a shell script disguised as a photo, a GIF, a decompression bomb and a 9 MB file;
- path traversal to `.env` and the database;
- secrets in public responses, and a cross-site CORS read.

Re-run it against the live site with `--base-url`.

Implemented in `backend/app/utils/security.py`:

| Protection | What it does | Setting (default) |
|---|---|---|
| **Admin key** | `POST/PUT/DELETE /api/products` and `POST /api/evaluate` require the `X-Admin-Token` header. With no key configured, those endpoints are **disabled**, so the default is closed | `ADMIN_TOKEN` (unset) |
| **Search rate limit** | Each visitor gets a fixed number of search requests per window, then HTTP 429 with a friendly "please wait" message | `SEARCH_RATE_LIMIT=60` per `SEARCH_RATE_WINDOW_S=300` |
| **Per-visitor AI budget** | Past it, searches keep working but without Gemini extras (query understanding, captions, explanations) | `LLM_CALLS_PER_IP=40` per `LLM_IP_WINDOW_S=600` |
| **Global daily AI cap** | Total Gemini calls per day across all visitors, so the bill can't run away | `LLM_DAILY_LIMIT=450` (kept under the Gemini free tier, about 500 requests a day) |
| **Upload safety** | JPG/PNG only, 8 MB maximum, decoded by Pillow with decompression-bomb protection | `MAX_UPLOAD_MB=8` |

Visitors are identified by the **right-most** `X-Forwarded-For` entry, which is added by the hosting proxy. Client-supplied entries are ignored, so the limits can't be dodged by faking the header. CLI scripts and admin-started evaluations aren't limited. `GET /api/health` reports `ai_calls_today`. The limits are in memory, which suits a single container. Several replicas would need a shared store such as Redis.

The Lab page (`#lab`) asks for the admin key before re-running the evaluation.

## 15. Cost per request and response time

Measured with `backend/scripts/benchmark.py` on 2026-12-26: 10 real requests per scenario through the same code the API uses. Gemini tokens are counted from each response and priced at Google's list price for `gemini-3.5-flash-lite`: **$0.3 per 1M input tokens** and **$2.5 per 1M output tokens**, thinking included ([pricing](https://ai.google.dev/gemini-api/docs/pricing)). Photos are mirrored so they miss the caption cache, which gives the true uncached cost. Times are server processing on an Apple M5; network time is extra. Full output: [`evaluation/benchmark.md`](../evaluation/benchmark.md).

| What happens | Median | p95 | Gemini calls | Tokens in / out | Cost |
|---|---|---|---|---|---|
| **Search results** for typed text (hybrid retrieval) | 18 ms | 30 ms | 0 | 0 / 0 | $0 |
| **Search results** for a photo or camera scan | 17 ms | 629 ms | 0 | 0 / 0 | $0 |
| Typed search **with** Gemini query understanding | 3,238 ms | 5,032 ms | 1 | 394 / 98 | $0.00036 |
| "Why this matches" for 12 results (loads after results) | 4,884 ms | 7,229 ms | 1 | 899 / 438 | $0.00136 |
| Same, for a photo (caption + explanations) | 8,162 ms | 13,968 ms | 2 | 2,069 / 463 | $0.00178 |
| Approach 2 photo search (Lab only) | 3,519 ms | 7,366 ms | 1 | 1,148 / 29 | $0.00042 |

**Per search, everything included**

| User action | Cost per search | Per 1,000 searches | Results visible after |
|---|---|---|---|
| Typed search (query understanding + explanations) | $0.0017 | $1.73 | about 3 s median, 5 s at most (the cap); explanations follow |
| Photo or camera search (+ explanations) | $0.0018 | $1.78 | **about 20 ms**; explanations follow in about 8 s |

**What it costs to run Visora today: $0.**
- **Gemini:** the API key is on Google's **free tier with no billing account**, so it can't be charged. Visora caps itself at 450 Gemini calls a day (`LLM_DAILY_LIMIT`), under the free allowance. After that, search continues without the AI extras.
- **Hosting:** the free Hugging Face Spaces CPU tier.
- **The dollar figures above** are what the same traffic would cost on Google's paid tier.

**Latency, before and after the time cap:** query understanding's p95 was **100.9 s** before (a busy model plus a slow fallback model) and **5.0 s** after (the 5 s cap, and the slow fallback removed). Search results themselves never wait on explanations.

## 16. Failures, trade-offs and what didn't work

This project changed direction several times because measurements contradicted assumptions. These are the failures, kept on purpose.

**Things that failed and were fixed**

| What went wrong | How it was found | What was done |
|---|---|---|
| A black T-shirt photo returned white and grey T-shirts | A user testing the app | Colour-aware re-ranking: photo Recall@10 21.2% → 41.3% (section 8) |
| `gemini-2.5-flash` was retired for new keys; `gemini-3.5-flash` took **about 100 s per call** | The first live call failed; benchmark | Switched to `gemini-3.5-flash-lite` with minimal thinking (about 1–4 s). Removed the slow model from the fallback chain |
| Query understanding had a **101-second** slow case (p95) | Cost and latency benchmark | Hard 5 s cap; past it, the search goes on without query understanding (section 15) |
| "Cotton" extracted by the LLM became a hard filter and returned **zero** T-shirts | Manual test | Sparse attributes (material, fit, style) are soft: they shape the embedding but never filter |
| An AI query with no matches ("brown women's jacket under ₹3,000") showed an empty page | Manual test | LLM-derived filters relax one at a time (colour → brand → gender → category); filters the user set are never relaxed |
| A **decompression bomb** (155 KB file → 49 megapixels) was accepted | Security pass | Pixel-count check from the image header, before decoding |
| Rate limits could be dodged by faking `X-Forwarded-For` | Code review during the security pass | Use the proxy-added (right-most) address |
| Kaggle per-file downloads hit **HTTP 429** after about 60 files | Download attempt | Downloaded the 25 GB archive once, extracted only our 4,700 products, deleted the archive |

**Results that contradicted the plan**
- **Sharper images didn't raise strict Recall@10** (24.2% → 21.2% for plain CLIP), even though the right product type in the top 10 rose from 77% to 85%. Strict labels require the exact colour name, and sharper photos expose fine shade differences.
- **The first text evaluation flattered the AI.** With catalogue-worded queries, plain BM25 nearly matched it (81.4% vs 84.7%). Only natural-wording queries showed the real gap (8.5% vs 47.4%), so they were added.
- **The original text design was wrong for real users.** BGE was chosen for text because it won on catalogue wording, but it loses to CLIP on natural wording (29.8% vs 44.1%). The default became hybrid fusion.
- **The caption pipeline (Approach 2) loses to direct CLIP on photos** (17.1% vs 41.3%) and is about 60× slower, partly through vocabulary mismatch: Gemini says "tan", the catalogue says "Mushroom Brown".

**Known weaknesses that remain**
- **Colour detection is imperfect:** 23 of 40 exact colour families and 35 of 40 categories on the test photos. Misses are mostly near shades (navy/blue, brown/beige) or busy prints read as "multicoloured".
- **Labels are derived from dataset attributes, not hand-checked** (`evaluation/review.html` exists for that). They're also strict: a navy result for a "blue" query counts as wrong.
- **Possible overfitting:** the re-ranking boosts were tuned on the same 40 photo queries they're scored on. The setting was taken from the middle of a broad plateau to limit this, but a separate held-out query set would be better.
- **Prices are historical** Myntra listings (about 2011–2017). Some size lists are untidy (kids' and chest sizes mixed with S–XXL).
- **Free-tier limits:** about 450 Gemini calls a day, roughly 250 AI-enhanced searches. After that, search still works without explanations or query understanding. The free Hugging Face Space sleeps after about 48 h idle and takes about a minute to wake.

**Trade-offs chosen deliberately**

| Choice | Gain | Cost |
|---|---|---|
| Gemini query understanding on text | natural wording 47.4% → 69.1% | about 4 s and money per search, capped at 5 s |
| Explanations loaded **after** results | results appear in milliseconds | explanations arrive 2–10 s later |
| Hybrid instead of a single text pipeline | robust to both wordings | about 3× the retrieval time (still about 20 ms) |
| Colour re-ranking from a 150-candidate pool | +20 points photo recall | about 10 ms; slightly lower category precision (85.0% → 84.2%) |
| Free tier only (no billing) | $0 to run | daily AI cap; Google may use free-tier inputs to improve its products |
| Small `ViT-B/32` CLIP on CPU | runs free, fast enough | weaker than larger or fashion-tuned models |

## 17. Limitations and future work

- **Fashion-tuned embeddings.** `Marqo/marqo-fashionSigLIP` loads through `open_clip` and only needs a change to `CLIP_MODEL`/`CLIP_PRETRAINED` plus re-ingestion. It's the obvious experiment to try.
- **Hybrid retrieval.** Combine both approaches with reciprocal-rank fusion.
- **Colour normalisation.** Map the 37 dataset colours to families (brown/tan/mushroom → brown) for softer matching and fairer labels.
- **Human-verified labels.** Finish reviewing `review.html` and add graded relevance (nDCG).
- **Historical prices.** Prices are as listed on Myntra years ago. A live product feed would be needed for current prices.
- **Docker / docker-compose.** Planned next. PostgreSQL also needs only `DATABASE_URL`.
