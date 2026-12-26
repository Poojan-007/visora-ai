"""Zero-shot attribute detection with CLIP, used to make photo search colour-aware.

Why: raw CLIP image similarity is dominated by shape, garment type and photo
style (e.g. "product shot on white background"). Colour is a weaker signal, so
a white T-shirt shot the same way can outrank a black one. We fix this by:

  1. asking CLIP which colour family and which category the uploaded photo
     shows (compare the image vector with text vectors like "a photo of a
     black garment"), giving a probability for each;
  2. softly boosting candidates whose catalogue colour/category match.

No extra model or API call: it reuses the CLIP vector we already computed.
"""
from functools import lru_cache

import numpy as np

from app.embeddings.clip_embedder import get_clip_embedder

# Catalogue colour name -> coarse colour family (shades a shopper would accept as "the same colour")
COLOUR_FAMILY: dict[str, str] = {
    "Black": "black", "Charcoal": "black",
    "White": "white", "Off White": "white", "Cream": "white",
    "Grey": "grey", "Grey Melange": "grey", "Silver": "grey",
    "Blue": "blue", "Turquoise Blue": "blue", "Teal": "blue",
    "Navy Blue": "navy",
    "Red": "red", "Maroon": "red", "Burgundy": "red", "Rust": "red",
    "Pink": "pink", "Magenta": "pink", "Peach": "pink", "Mauve": "pink",
    "Purple": "purple", "Lavender": "purple",
    "Green": "green", "Olive": "green", "Sea Green": "green",
    "Yellow": "yellow", "Mustard": "yellow", "Gold": "yellow",
    "Orange": "orange",
    "Brown": "brown", "Coffee Brown": "brown", "Mushroom Brown": "brown", "Tan": "brown",
    "Beige": "beige", "Khaki": "beige", "Nude": "beige",
    "Multi": "multicoloured",
}
FAMILIES = sorted(set(COLOUR_FAMILY.values()))
FAMILY_PROMPT = {"navy": "navy blue", "multicoloured": "multicoloured"}

CATEGORY_PROMPT = {
    "Tshirts": "a t-shirt", "Shirts": "a button-up shirt", "Tops": "a women's top", "Sweatshirts": "a sweatshirt or hoodie",
    "Sweaters": "a knitted sweater", "Jackets": "a jacket", "Dresses": "a dress", "Jeans": "a pair of jeans",
    "Trousers": "a pair of trousers", "Shorts": "a pair of shorts", "Track Pants": "a pair of track pants",
    "Casual Shoes": "a pair of casual shoes or sneakers", "Sports Shoes": "a pair of sports running shoes",
    "Formal Shoes": "a pair of formal leather shoes",
}

# CLIP's learned temperature: turns cosine similarities into a sharp softmax.
LOGIT_SCALE = 100.0


# Shades a shopper would accept as a near match get partial credit.
NEIGHBOURS: dict[str, set[str]] = {
    "black": {"grey", "navy"}, "grey": {"black", "white"}, "white": {"grey", "beige"},
    "navy": {"blue", "black"}, "blue": {"navy"}, "brown": {"beige"}, "beige": {"brown", "white"},
    "red": {"pink", "orange"}, "pink": {"red", "purple"}, "purple": {"pink"},
    "orange": {"red", "yellow"}, "yellow": {"orange"}, "green": set(), "multicoloured": set(),
}


def family_of(colour: str | None) -> str | None:
    return COLOUR_FAMILY.get(colour or "")


def colour_match(colour_probs: dict[str, float], product_colour: str | None) -> float:
    """Expected colour agreement (0..1) between the photo and a product."""
    fam = family_of(product_colour)
    if fam is None:
        return 0.0
    score = colour_probs.get(fam, 0.0)
    score += 0.5 * sum(colour_probs.get(n, 0.0) for n in NEIGHBOURS.get(fam, ()))
    return min(score, 1.0)


class AttributeDetector:
    """Joint colour x category prompts ("a photo of a black t-shirt") keep CLIP's
    attention on the product itself; colour and category probabilities are then
    the marginals of the joint distribution."""

    def __init__(self):
        clip = get_clip_embedder()
        self.families = FAMILIES
        self.categories = list(CATEGORY_PROMPT)
        prompts = [
            f"a photo of {CATEGORY_PROMPT[c].replace('a ', f'a {FAMILY_PROMPT.get(f, f)} ', 1).replace('a pair of', 'a pair of')}"
            if not CATEGORY_PROMPT[c].startswith("a pair of")
            else f"a photo of a pair of {FAMILY_PROMPT.get(f, f)} {CATEGORY_PROMPT[c][len('a pair of '):]}"
            for f in FAMILIES for c in self.categories
        ]
        self.joint_vecs = clip.embed_texts(prompts)  # (families * categories, dim)

    def detect(self, image_vec: np.ndarray) -> tuple[dict[str, float], dict[str, float]]:
        """Return (colour-family probabilities, category probabilities) for a CLIP image vector."""
        z = LOGIT_SCALE * (self.joint_vecs @ image_vec)
        p = np.exp(z - z.max())
        p = (p / p.sum()).reshape(len(self.families), len(self.categories))
        colours, cats = p.sum(axis=1), p.sum(axis=0)
        return (dict(zip(self.families, colours.round(4).tolist())),
                dict(zip(self.categories, cats.round(4).tolist())))


@lru_cache
def get_attribute_detector() -> AttributeDetector:
    return AttributeDetector()
