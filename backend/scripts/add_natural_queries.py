"""Add 'natural' text queries: how real shoppers phrase things, not catalogue words.

The original text queries ("women's maroon jacket") reuse the catalogue's own
words, which flatters keyword search (BM25). Real users say "hoodie" for
Sweatshirts, "sneakers" for Casual Shoes, "burgundy" for Maroon. These queries
keep the SAME groups and relevance labels, but rephrase them with fixed synonym
rules (deterministic and reproducible, no LLM involved).

Run from backend/:  ../.venv/bin/python scripts/add_natural_queries.py
"""
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
QFILE = ROOT / "evaluation/queries.json"

CATEGORY = {
    "Tshirts": ["tee", "crew neck tee", "graphic tee"], "Shirts": ["button-down", "collared shirt"],
    "Tops": ["blouse", "top for daily wear"], "Sweatshirts": ["hoodie", "pullover"],
    "Sweaters": ["jumper", "knitwear"], "Jackets": ["windcheater", "outer layer jacket"],
    "Dresses": ["frock", "one-piece dress"], "Jeans": ["denims", "denim pants"],
    "Trousers": ["pants", "chinos"], "Shorts": ["half pants", "bermudas"],
    "Track Pants": ["joggers", "trackies"], "Casual Shoes": ["sneakers", "everyday shoes"],
    "Sports Shoes": ["running shoes", "trainers"], "Formal Shoes": ["office shoes", "dress shoes"],
}
COLOUR = {
    "Maroon": "burgundy", "Navy Blue": "dark blue", "Grey Melange": "heather grey", "Charcoal": "dark grey",
    "Off White": "ivory", "Cream": "ivory", "Beige": "sand coloured", "Khaki": "sand coloured",
    "Olive": "army green", "Magenta": "hot pink", "Lavender": "light purple", "Teal": "blue-green",
    "Turquoise Blue": "aqua", "Mustard": "dark yellow", "Peach": "light orange", "Tan": "camel",
    "Coffee Brown": "dark brown", "Mushroom Brown": "taupe", "Silver": "metallic grey",
}
WHO = {"Men": ["for men", "for him"], "Women": ["for women", "for her"], "Boys": ["for a boy", "for boys"],
       "Girls": ["for a girl", "for girls"], "Unisex": ["unisex", "for anyone"]}
TEMPLATES = ["looking for a {colour} {cat} {who}", "{colour} {cat} {who}", "need {colour} {cat} {who}"]


def main() -> None:
    queries = json.loads(QFILE.read_text())
    queries = [q for q in queries if q["type"] != "natural"]  # idempotent re-runs
    rng = random.Random(23)
    natural = []
    for q in [q for q in queries if q["type"] == "text"]:
        g = q["group"]
        text = rng.choice(TEMPLATES).format(
            colour=COLOUR.get(g["colour"], g["colour"].lower()),
            cat=rng.choice(CATEGORY.get(g["category"], [g["category"].lower()])),
            who=rng.choice(WHO.get(g["gender"], [""])),
        ).strip()
        natural.append({**{k: v for k, v in q.items() if k not in ("id", "type", "text")},
                        "id": q["id"].replace("txt-", "nat-"), "type": "natural", "text": text})
    QFILE.write_text(json.dumps(queries + natural, indent=2))
    print(f"Added {len(natural)} natural queries, e.g.:")
    for n in natural[:6]:
        print(f"  {n['label']:<32} -> \"{n['text']}\"")


if __name__ == "__main__":
    main()
