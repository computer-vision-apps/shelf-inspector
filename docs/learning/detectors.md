# Anchor-free and DETR-style detectors, zero-shot and fine-tuned

## Two ways to turn image features into boxes

**Anchor-free dense detectors** (YOLOX, FCOS) predict at every position of a feature grid: "is there an object
centred here, how far are its four edges, and what class is it?" Thousands of predictions come out; NMS removes
the duplicates. They are fast and naturally produce many boxes, which suits shelves with hundreds of products.

**DETR-style detectors** (DETR, RT-DETR) use a fixed set of learned *queries*. Each query attends to the image and
outputs at most one box. Training matches queries to labelled objects one-to-one (the Hungarian algorithm), so
duplicates are discouraged during training and NMS is not needed. The catch for shelves: RT-DETR has **300
queries**, so it can never return more than 300 products per input. SKU-110K photos average about 147 products and
some exceed 300. The training script in this project therefore trains on 640 × 640 crops and the app would run it
on tiles ([`tools/train_detector.py`](../../tools/train_detector.py)).

**OWLv2**, the detector this app uses today, is closer to the dense family: its ViT-B/16 cuts the 960 × 960 input
into 60 × 60 = **3,600 patches** and predicts one box per patch, plus a score for each text prompt and a
class-agnostic "objectness" score ([`backend/vision/owlv2.py`](../../backend/vision/owlv2.py)).

## Zero-shot and fine-tuned

OWLv2 is *open-vocabulary*: it compares each patch's embedding with the embedding of a text prompt such as
"a product on a store shelf". Nobody trained it on shelves, so it is **zero-shot** for this task. You can change
what it looks for by changing the prompts ([`tools/export_models.py`](../../tools/export_models.py), `PROMPTS`).

Measured on 40 SKU-110K validation photos (tuning split, 6,319 labelled products):

| Setting | AP@0.5 | Time per photo (8 threads) |
| --- | --- | --- |
| Prompt score, one pass | 0.410 | 4.2 s |
| Objectness score, one pass | 0.464 | 4.2 s |
| Mean of prompt and objectness, one pass | **0.473** | 4.2 s |
| Mean of prompt and objectness, 2 × 2 tiles | **0.513** | 18.6 s |

Combining the prompt score with objectness helps because the prompt alone also matches shelf sections and signs,
while objectness alone does not know what a "product" is.

A **fine-tuned** detector learns from labelled shelves. Published SKU-110K detectors reach AP@0.5 around 0.9, far
above zero-shot, but training needs a GPU and the dataset's licence limits what you can do with the result: a model
trained on SKU-110K is for your own academic, non-commercial use and must not be shipped in the public demo. The
[training notebook](../../notebooks/train_rtdetr_sku110k.ipynb) is ready for a free Kaggle or Colab GPU; until it
has run, the trained path is "pending owner-run training".

## Try it

Edit `PROMPTS` in `tools/export_models.py`, run `python -m tools.export_models --queries`, then
`python -m tools.evaluate_products tune` and compare the tuning table. Only the validation split is used.
