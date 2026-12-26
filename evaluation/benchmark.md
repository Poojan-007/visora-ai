# Cost per request and response time

Measured 2026-12-26T13:58:03+00:00 · 10 requests per scenario · Gemini `gemini-3.5-flash-lite` at $0.3/1M input, $2.5/1M output tokens · Apple M5, 16 GB (CLIP/BGE on MPS); server processing time, excludes network.

| Scenario | Median | p95 | Gemini calls | Tokens in / out | Cost per request |
|---|---|---|---|---|---|
| Text search, no AI (hybrid retrieval) <br><sub>every text search without Gemini</sub> | 18 ms | 30 ms | 0 | 0 / 0 | $0.000000 |
| Text search + AI query understanding <br><sub>default for typed searches</sub> | 3,238 ms | 5,032 ms | 1 | 394 / 98 | $0.000362 |
| Photo / camera-scan search <br><sub>CLIP + colour re-rank, no Gemini</sub> | 17 ms | 629 ms | 0 | 0 / 0 | $0.000000 |
| AI explanations, text search (12 results) <br><sub>loads after results appear</sub> | 4,884 ms | 7,229 ms | 1 | 899 / 438 | $0.001364 |
| AI explanations, photo search (caption + 12 results) <br><sub>loads after results appear</sub> | 8,162 ms | 13,968 ms | 2 | 2,069 / 463 | $0.001778 |
| Caption-based photo search (Lab only) <br><sub>Approach 2, uncached</sub> | 3,519 ms | 7,366 ms | 1 | 1,148 / 29 | $0.000417 |

| Full user flow | Cost per search | Per 1,000 searches |
|---|---|---|
| Typed search (AI understanding + explanations) | $0.001726 | $1.73 |
| Photo or camera search (+ explanations) | $0.001778 | $1.78 |
