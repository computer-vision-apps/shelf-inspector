"""Exercise 6: which category does a product crop look most like?

`crop` is one embedding vector. `gallery` maps each category to a list of reference embeddings. Vectors are NOT
normalised: divide by their length yourself. A category's score is its single highest cosine similarity to the crop.

Return (best_category, best_score). Break ties by the category name in alphabetical order.
"""

Vector = list[float]


def best_match(crop: Vector, gallery: dict[str, list[Vector]]) -> tuple[str, float]:
    raise NotImplementedError("Write this: see exercises/test_cosine.py")
