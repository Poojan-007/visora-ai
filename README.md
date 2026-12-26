# Visora AI

**See it. Search it. Find it.** Find fashion from a photo, a camera scan, or everyday words.

> Visual Product Search: Module 1 (LLM fundamentals) + Module 2 (RAG / retrieval).
> Full details: [documentation/TECHNICAL_REPORT.md](documentation/TECHNICAL_REPORT.md)

---

## The problem

You see a T-shirt in an Instagram reel and want something like it. You don't know the brand, and typing "black tshirt" into a shop gives you a thousand random results.

Ordinary keyword search has two problems:
- **It can't take a photo at all.**
- **It needs the shop's exact words.** On this catalogue it finds 81% of the right products for "women's maroon jacket", but only **8.5%** for "burgundy windcheater for her".

**Visora AI** lets you search by what something *looks like*, or by how *you* would describe it.

**Who it's for:** online shoppers, and small online stores that want visual search.

## What it does

- 📷 **Search by photo:** upload a picture, or **scan live with your camera** like Google Lens.
- ⌨️ **Search by text:** type naturally, e.g. *"white sneakers for men under ₹3,000"*. The filters are worked out for you.
- 🔀 **Photo + text together:** e.g. a photo plus *"but cheaper"*.
- 🎛️ **Filters:** price, category, gender, colour, brand, size, material. They adapt to the category, so shoes show shoe sizes.
- 💬 **"Why this matches":** a short AI explanation under each result.
- 💸 **Cheaper alternatives:** similar-looking items that cost less, with the saving shown.
- 📱 Works on **phone, tablet and desktop**.

The catalogue has **4,659 real fashion products** with real photos, prices, sizes and fabrics.

## How it works

```
 photo / camera / text
         │
         ▼
 ┌──────────────────────────────┐      ┌───────────────────────────────┐
 │ Gemini (LLM)                 │      │ CLIP + BGE (embedding models) │
 │ • understands your request   │      │ • turn photos & text into     │
 │   ("under ₹3,000", "for men")│      │   vectors (lists of numbers)  │
 │ • explains each result       │      └──────────────┬────────────────┘
 └──────────────┬───────────────┘                     ▼
                │                   ┌────────────────────────────────────┐
                └──── filters ─────►│ ChromaDB vector database           │
                                    │ finds the closest products in ms   │
                                    └──────────────┬─────────────────────┘
                                                   ▼
                                    results + filters + explanations
```

- **Photo search:** CLIP compares your photo with every product photo. A colour check then moves the right colours up, so a black T-shirt photo returns black T-shirts.
- **Text search:** two models (CLIP and BGE) each find matches, and their results are merged (hybrid search).
- **The two approaches the course asks to compare:**
  - **Approach 1:** match the photo directly against product photos (CLIP).
  - **Approach 2:** Gemini describes the photo in words, and those words are matched against product descriptions.
- **Search never waits on Gemini.** If Gemini is slow or the free limit runs out, results still appear; only the explanations pause.

**Built with:** Python, FastAPI, CLIP, BGE, ChromaDB, Google Gemini, SQLite, React, Tailwind CSS.

## Results

Measured on **120 test queries** with known correct answers:
- **Photo:** 40 queries.
- **Text, catalogue wording:** 40 queries, e.g. "men's olive jacket".
- **Text, natural wording:** 40 queries, e.g. "army green windcheater for him".

**Recall@10** is the share of the correct products that appear in the top 10 results. Higher is better.

| Method | Photo | Text (catalogue words) | Text (natural words) |
|---|---|---|---|
| Colour histogram (**no AI**, baseline) | 11.0% | n/a | n/a |
| Keyword search, BM25 (**no AI**, baseline) | n/a | 81.4% | 8.5% |
| **Approach 1:** photo-to-photo (CLIP) | 21.2% | 50.8% | 44.1% |
| Approach 1 + colour fix | **41.3%** | n/a | n/a |
| **Approach 2:** caption-based | 17.1% | 84.7% | 29.8% |
| **Visora (what users get)** | **41.3%** | **98.3%** | **69.1%** |

**What this shows**
- **For photos, AI is clearly worth it:** 41.3% vs 11.0% without AI.
- **Approach 1 beats Approach 2 for photos** (41.3% vs 17.1%), and it's also much faster.
- **Keyword search collapses with natural wording** (8.5%). Visora still finds 69.1%.
- **The colour fix doubled photo accuracy** (21.2% → 41.3%). It came from a real bug: a black T-shirt photo was returning white T-shirts.

Every table, the tuning and the per-query results are in the [technical report](documentation/TECHNICAL_REPORT.md#8-evaluation-recall10).

## Speed and cost

| | Time | Cost |
|---|---|---|
| Search results (photo or text) | **about 20 ms** | $0 (runs on the server) |
| AI understanding of a typed search | about 3 s (capped at 5 s) | $0.0004 at Google's list price |
| AI explanations | 5–8 s, load *after* the results | about $0.0014–0.0018 |

**Running cost today: $0.**
- **Gemini:** free tier, with no billing account linked.
- **AI usage cap:** Visora caps itself at 450 Gemini calls a day, which is under Google's free allowance.
- **Hosting:** free Hugging Face Spaces.
- **At paid prices:** it would be about **$1.75 per 1,000 searches**.

Details: [evaluation/benchmark.md](evaluation/benchmark.md)

## Security

**24 real attacks were run against the server, and all 24 were blocked.** Log: [evaluation/security_report.md](evaluation/security_report.md)

- **Admin key:** changing, deleting or adding products, and running the evaluation, all need a secret admin key.
- **Rate limits:** each visitor has a search limit and a Gemini limit, and there's a daily Gemini cap.
- **Safe uploads:** JPG/PNG only, 8 MB max. A fake image, a GIF or a "decompression bomb" is rejected.
- **Injection and secrets:** SQL injection, prompt injection and path-traversal attempts don't work, and secrets never appear in responses.

## What didn't work (and what we learned)

- **Photo search ignored colour at first.** Fixed with a colour-aware re-ranking step, which doubled photo accuracy.
- **A Gemini model took about 100 s per call** and made some searches hang. Fixed by switching models and adding a 5-second cap.
- **The first text test was too easy.** Its queries used the catalogue's own words, so even simple keyword search scored 81%. Natural-wording queries showed the real difference.
- **Sharper photos didn't raise the strict score**, although the right *type* of product in the top 10 rose from 77% to 85%. The test labels need the exact colour name ("Mushroom Brown" vs "Brown").
- **Limits that remain:**
  - Colour detection is right for about 6 of 10 photos.
  - Test labels come from the dataset, not from people checking them.
  - Prices are old Myntra listings (about 2011–2017).
  - The free tier allows about 250 AI-assisted searches a day.

## Run it yourself

You need macOS or Linux, [`uv`](https://docs.astral.sh/uv/), and a free Gemini API key from https://aistudio.google.com/apikey.

```bash
# 1. Install (Python 3.12; Node.js is included)
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r backend/requirements.txt
# create a file named .env with your own values:
printf 'GEMINI_API_KEY=your-key-here\nADMIN_TOKEN=any-long-random-secret\n' > .env

# 2. Build the product catalogue and the test queries
cd backend
../.venv/bin/python scripts/ingest_dataset.py
../.venv/bin/python scripts/build_eval_queries.py
../.venv/bin/python scripts/add_natural_queries.py

# 3. Start the backend (keep this terminal open)
../.venv/bin/uvicorn app.main:app --port 8010
```

```bash
# 4. In a second terminal, from the project folder: start the website
cd frontend
PATH="../.venv/bin:$PATH" npm install
PATH="../.venv/bin:$PATH" npm run dev
```

Open **http://localhost:5180**. The developer and evaluation pages are at **http://localhost:5180/#lab**.

All other settings (models, limits, ports) have sensible defaults in `backend/app/config.py`. Any of them can be overridden in `.env`, e.g. `LLM_DAILY_LIMIT=450`.

Optional: for sharp photos and real prices, download the full Kaggle dataset first. See the [technical report](documentation/TECHNICAL_REPORT.md#9-dataset).

**Useful commands** (run from `backend/`)

| Command | What it does |
|---|---|
| `../run_tests.sh` | runs all 106 tests (backend + frontend) |
| `../.venv/bin/python scripts/run_evaluation.py` | re-measures Recall@10 |
| `../.venv/bin/python scripts/security_check.py` | runs the 24 security attacks |
| `../.venv/bin/python scripts/benchmark.py` | measures speed and cost |

## Project structure

```
backend/     FastAPI app: search, AI, database, security, tests
frontend/    React website
evaluation/  test queries, results, security report, benchmark
datasets/    product images (generated, not in git)
documentation/TECHNICAL_REPORT.md   full technical details
```

## Credits

- **Products:** [Fashion Product Images Dataset](https://www.kaggle.com/datasets/paramaggarwal/fashion-product-images-dataset) by Param Aggarwal (MIT licence). The photos come from Myntra listings.
- **AI models:** OpenCLIP (LAION), BAAI BGE and Google Gemini.

Full licence list: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)
