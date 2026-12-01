# Debug this failure: thin gaps along a shelf edge

![Coke shelves with thin false gaps along the shelf edge](../docs/evidence/failures/shelf-edge.jpg)

On `data/photos/coke-shelves.jpg` the app reports several gap candidates that are only a few pixels tall and sit
on the metal shelf edge, below the bottles. Nobody would call those "empty shelf".

**Your task:** find out why they appear, change one thing to remove most of them, and show that you did not lose
the real gap at the left of the same shelf.

## Questions to answer

1. Which detected boxes create the extra row that these gaps belong to? Draw them.
2. Why do those boxes survive the filters in `select`? Which numbers would you look at?
3. Why does a row made of those boxes produce gaps at all? Think about `full_width` and `min_row_products`.
4. Propose a rule. Is it about the box shape, the row's height, or the gap's height? What could it break on a
   shelf of very flat products, such as chocolate bars?

## Where to look

- [`backend/vision/products.py`](../backend/vision/products.py): `select` (score, size and NMS filters).
- [`backend/vision/rows.py`](../backend/vision/rows.py): how rows are formed.
- [`backend/vision/gaps.py`](../backend/vision/gaps.py): `row_gaps`, `GapSettings`.
- [`tools/failure_gallery.py`](../tools/failure_gallery.py) redraws the picture after your change.
- [`tools/evaluate_gaps.py`](../tools/evaluate_gaps.py): run `tune` (validation photos only) before `report`.

## How to check

```powershell
.\.venv\Scripts\python.exe -m tools.failure_gallery
.\.venv\Scripts\python.exe -m tools.evaluate_gaps tune
```

Write down the validation precision and recall before and after your change. Only then look at the test photos,
once, and record what changed there too.
