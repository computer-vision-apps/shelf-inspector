# Embeddings and cosine similarity

An **embedding** turns an image into a list of numbers such that similar-looking images get similar lists. This
app uses DINOv2-small: each product crop becomes **384 numbers**
([`backend/vision/embedding.py`](../../backend/vision/embedding.py)).

## Cosine similarity

Two embeddings are compared by the angle between them, not their length:

cos(a, b) = (a · b) / (‖a‖ ‖b‖)

Worked example with 2-number embeddings: a = (3, 4), b = (4, 3).

- a · b = 12 + 12 = 24; ‖a‖ = ‖b‖ = 5.
- cos = 24 / 25 = **0.96**: nearly the same direction.
- For c = (−4, 3): a · c = −12 + 12 = 0, so cos = **0**: unrelated.

The app scales every embedding to length 1 first, so a plain dot product is the cosine.

## Matching a crop to a category

The reference gallery holds 40 crops per category (drinks, snacks, pantry, household) from sample photos. One of those photos also supplied crops for the constructed comparison. A crop's score for a category is the **mean of its 3 highest similarities** to that category's
references ([`backend/vision/matching.py`](../../backend/vision/matching.py)); averaging a few neighbours is less
fragile than trusting one.

If the planogram expects *snacks* at that spot but the crop scores 0.62 for household and 0.45 for snacks, the
margin is 0.17. The app flags "possibly misplaced" when the margin is at least **0.14**, a value chosen on the
validation crops to keep false flags at or below 10 %.

## How well it works here

On 130 comparison crops, the best category agreed with the program label **37 %** of the time (pantry: 26 %). The pantry references
are spices and honey; the test pantry items are pasta bags. "Pantry" is too broad a category for 40 references
from two photos. With the app's margin, 28 of 35 flags were right and 28 of 130 constructed mismatches were flagged
([evaluation](../evaluation.md)). Useful matching needs reference photos of the store's own products, taken the way
the store's shelves will be photographed.

## Try it

Exercise 6 asks you to write the top-1 match, including normalising the vectors.
