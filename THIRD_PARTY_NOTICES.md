# Third-party notices

Visora AI uses the following third-party data, models and software. Each is the
property of its respective owners and is used under the licence stated by them.
Check each link for the authoritative, current licence text.

## Dataset

**Fashion Product Images Dataset**, by Param Aggarwal
- Source: https://www.kaggle.com/datasets/paramaggarwal/fashion-product-images-dataset
- Small-image mirror used for product selection: https://huggingface.co/datasets/ashraq/fashion-product-images-small
- Licence: **MIT**, as stated on the Kaggle dataset page.
- Product photos and listing data originate from Myntra product listings. Prices are historical listing prices.

The MIT licence permits use, copying, modification and distribution, provided the copyright
and permission notice is included. The full notice is on the dataset page above. It is
reproduced in substance here:

> Permission is hereby granted, free of charge, to any person obtaining a copy of this
> software and associated documentation files (the "Software"), to deal in the Software
> without restriction, including without limitation the rights to use, copy, modify, merge,
> publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons
> to whom the Software is furnished to do so, subject to the following conditions: The above
> copyright notice and this permission notice shall be included in all copies or substantial
> portions of the Software. THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND.

## AI models

| Model | Used for | Source |
|---|---|---|
| CLIP ViT-B/32, LAION-2B weights (`laion2b_s34b_b79k`) via OpenCLIP | image and text embeddings, colour/category detection | https://github.com/mlfoundations/open_clip · https://huggingface.co/laion/CLIP-ViT-B-32-laion2B-s34B-b79K |
| BAAI/bge-small-en-v1.5 | text embeddings (caption-based search) | https://huggingface.co/BAAI/bge-small-en-v1.5 |
| Google Gemini (API) | query understanding, image captions, explanations | https://ai.google.dev/gemini-api/terms |

## Main software libraries

FastAPI, Uvicorn, Pydantic, SQLAlchemy, ChromaDB, PyTorch, OpenCLIP, sentence-transformers,
Pillow, NumPy, google-genai, React, Vite, Tailwind CSS. Each is distributed under its own
open-source licence (MIT, BSD or Apache-2.0); see each project's repository.
