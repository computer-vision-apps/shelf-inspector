# User guide

How to use each part of Shelf Inspector. Screenshots show the sample photos from Wikimedia Commons (authors and
licences in the [dataset register](dataset-register.md)).

[Check a shelf photo](#check-a-shelf-photo) · [Products and gaps on the photo](#products-and-gaps-on-the-photo) ·
[The findings table](#the-findings-table) · [Review a finding](#review-a-finding) ·
[Planograms and possibly misplaced products](#planograms-and-possibly-misplaced-products) ·
[Before and after](#before-and-after) · [Export](#export) ·
[Saved inspections, retention and delete](#saved-inspections-retention-and-delete) ·
[How well it works](#how-well-it-works)

## Check a shelf photo

**What it does.** Runs the product detector on a sample shelf or on your own photo and lists what needs a look.

**When to use it.** You have a photo of a shelf and want to know where products are missing before you walk the
aisle or restock.

**How to use it.**

1. In **Choose a shelf**, pick a **Real photo** sample in **Image source**, or **Your own photos**.
2. For your own photo, choose a JPEG or PNG in **Before photo**. Optionally add an **After photo (optional)** of the
   same shelf.
3. Leave the four corners at the photo's edges to check the whole photo, or click the photo (or type the numbers)
   to move the corners onto one shelf section, clockwise from the top left. **Use image corners** resets them.
4. Tick **I have permission to use these photos.** The box becomes available once a before photo is chosen. The tick
   applies to the photos you chose: replacing, adding or removing either one clears it. **Remove before photo** and
   **Remove after photo** take a photo out again, and changing **Image source** discards both.
5. Keep **Detector** on **Product detector (OWLv2, zero-shot)** and select **Run inspection**. When the run succeeds
   the form is emptied, so you can choose the next photo, including the same file again. If the run is refused, for
   example while another inspection is running, your photos and corners stay in place so you can try again.

**If the page cannot load.** When the shelf options do not arrive, the form is replaced by a message and **Retry
loading shelf options**; nothing can be sent until they load. Open and saved inspections stay usable. The saved list
has its own **Retry loading saved inspections** button.

**What you see.** The status line says the check is running; with the product detector it can take tens of seconds on a CPU.
Then the inspection opens below.

![The Choose a shelf card with a real photo selected](media/setup.png)

![Your own photo with its four shelf corners](media/upload.png)

**How it works.** The browser shrinks photos larger than 2,400 px and sends them to the app's server, which checks
the file type and size before decoding, turns the photo upright from its EXIF data, and analyses it
([`backend/inspection/service.py`](../backend/inspection/service.py)). If you moved the corners, that region is
straightened first.

**Limits.** JPEG or PNG only, up to 4 MB and 10 megapixels after shrinking. Photos taken from a steep angle work
badly; mark the shelf's corners or step back and shoot square-on. The synthetic samples use the older brightness
and appearance detectors, which only understand the drawn three-facing test shelf.

## Products and gaps on the photo

**What it does.** Draws every detected product and every finding on the photo.

**When to use it.** To see at a glance where the app thinks the shelf is empty, and whether it found the products
around each gap.

**How to use it.**

1. In **Image view**, switch between **Original photo** and **Straightened shelf**.
2. Set **Zoom** to **150%** and scroll inside the image to inspect a spot.
3. Use **Show findings** and **Show detected products** to turn the outlines on and off.

**What you see.** Thin blue boxes are detected products. Dashed yellow outlines are possible gaps (G1, G2, …) and
possibly misplaced products (P1, P2, …); the selected finding is outlined in white. Below the photo, the exposure
line gives the share of blown-out highlights and deep shadow, two common causes of mistakes.

![A real shelf with detected products and gap outlines](media/overlay.png)

**How it works.** The detector looks at the photo in one pass (or in 2 × 2 overlapping tiles in the tiled
setting) and returns boxes in photo pixels ([`backend/vision/products.py`](../backend/vision/products.py),
[`tiling.py`](../backend/vision/tiling.py)). If you straightened a region, each outline is mapped back to the
original photo with the inverse of the straightening transform.

**Limits.** Outlines are boxes, not exact product shapes. Previews are shrunk to 1,200 px and kept for 24 hours.

## The findings table

**What it does.** Lists each possible gap and possibly misplaced product with a score and the reason for doubt.

**When to use it.** To work through the findings one by one, with a keyboard or screen reader if you prefer.

**How to use it.**

1. Read **Finding** (its label and shelf row), **What the app sees**, **Score** and **Your review**.
2. With two photos, choose which one in **Findings image**.
3. Select **Review G1** (or another finding) to open its review form.

**What you see.**

| Column | Meaning |
| --- | --- |
| Finding | G = possible gap, P = possibly misplaced (placement); then the shelf row (counted from the top) or "Bare shelf" |
| What the app sees | "Potential shelf gap" or "Possibly misplaced", then the reason |
| Score | For gaps, how wide the space is compared with a typical product (100 % = at least twice the minimum gap width). For misplaced products, the similarity to the category it looks like |
| Your review | "Unreviewed" until you save a decision |

Reasons: **Wide space between products** (the plain case); **Detector sees empty shelf**; **Neighbouring products
uncertain** (the products either side were weak detections); **Glare obscures detail**; **Something is in the space
but was not boxed** (busy texture, maybe an undetected product or an obstruction). A finding marked **Uncertain**
needs a closer look. The summary line above the table counts potential gaps, possibly misplaced products,
unresolved findings and the category mismatches you recorded.

![The findings table for a real shelf](media/findings.png)

**How it works.** Products are grouped into shelf rows by their bottom edge; in each row, a space wider than twice
the row's median product width becomes a gap; then the pixels in the space are checked for glare and texture
([`backend/vision/rows.py`](../backend/vision/rows.py), [`gaps.py`](../backend/vision/gaps.py)).

**Limits.** A product the detector missed looks exactly like a gap. Price tags are sometimes boxed as products and
create thin false gaps along a shelf edge. See the [failure gallery](evaluation.md#failure-gallery).

## Review a finding

**What it does.** Records your decision on a finding, with a reason, as a new version that survives reloads.

**When to use it.** For every finding you have checked against the photo or the real shelf.

**How to use it.**

1. Select **Review G1** in the findings table. The form opens below the table with its heading focused.
2. In **Decision**, choose **Accept prediction**, **Reject as unresolved**, or **Correct label**. To correct, pick
   the **Corrected label** (for example **Appears occupied** for a false gap).
3. Choose a **Reason**, such as **Glare obscures detail** or **Occlusion**.
4. If the spot has a product, you can record the **Category you see (optional)**.
5. Select **Save review**. Open **Version history** to see earlier decisions.

**What you see.** "Review saved." in the status line, and **Your review** updated in the table. The app's original
label stays visible next to yours.

![The review form for a gap](media/review.png)

**How it works.** Each save appends one review event to the database, with the version number you were looking
at. If someone saved a newer version in the meantime, the app refuses your save, reloads the latest version and
tells you ([`backend/store/store.py`](../backend/store/store.py)).

**Limits.** Up to 32 reviews per finding. A review applies to one finding in one inspection; it does not teach the
detector anything.

## Planograms and possibly misplaced products

**What it does.** Compares each detected product with the category the planogram expects at that spot and flags the
ones that look like another category.

**When to use it.** When you have a layout for the shelf (which category belongs on which part of each shelf) and
want to find products put back in the wrong place.

**How to use it.**

1. Choose the product detector, then pick a layout in **Planogram**. The note under it explains the layout. The
   sample **Household bay · demo layout** goes with the **Real photo · household bay, mostly empty** sample.
2. Select **Run inspection**.
3. Review each **Possibly misplaced** finding like any other. The **Category you see (optional)** field starts at
   the category the app thinks it is.

**What you see.** Rows labelled P1, P2, … with "Planogram expects Drinks" and "Looks like Household".

![Possibly misplaced products against the demo layout](media/misplaced.png)

**How it works.** Each product crop becomes a 384-number embedding (DINOv2). Its similarity to each category is the
mean of its three closest reference crops in that category; if another category beats the expected one by at least
0.14, it is flagged ([`backend/vision/matching.py`](../backend/vision/matching.py),
[`backend/inspection/planogram.py`](../backend/inspection/planogram.py)). Layouts are JSON files in
[`data/planograms/`](../data/planograms).

**Limits.** The reference crops cover four broad categories (drinks, snacks, pantry, household) from a few photos.
The comparison swapped expected categories on crops, and the sample layout is invented. The
[placement results](evaluation.md#constructed-placement-mismatches) describe that comparison.

## Before and after

**What it does.** Puts two photos of the same shelf side by side and compares their results.

**When to use it.** To check what changed after restocking, or between two visits.

**How to use it.**

1. Under **Your own photos**, add a **Before photo** and an **After photo (optional)** of the same shelf, from the
   same spot. Add both capture times or neither.
2. Select **Run inspection**. Use **Findings image** to switch the table between the two photos.

**What you see.** For real photos, **Totals before and after**: potential gaps, unresolved findings and detected
products for each photo, after your reviews. For the synthetic three-facing shelf, **Before and after** compares
each facing position.

![The before-and-after table for the synthetic glare sample](media/compare.png)

**How it works.** Each photo is analysed on its own; the totals are computed when you open the inspection, so they
include your latest reviews ([`backend/inspection/service.py`](../backend/inspection/service.py)).

**Limits.** Real photos are compared by totals, not spot by spot: the app does not align the two photos.

## Export

**What it does.** Downloads the inspection as `shelf-findings.json`.

**When to use it.** To keep a record, share findings, or analyse them elsewhere.

**How to use it.** Select **Export findings** at the top of the inspection.

**What you see.** A JSON file with each photo's size and SHA-256, the detector and planogram used, every finding
with its polygon in photo pixels, score, reason, the app's label, your latest review and the full review history,
the detected products, and the per-photo totals. It contains no image data.

![The Export findings and Delete inspection buttons](media/export.png)

**How it works.** The export is the stored report with the reviews merged in, sent as a download
([`backend/api/app.py`](../backend/api/app.py)).

**Limits.** Once downloaded, the file is yours to protect and delete; the app's retention does not reach it.

## Saved inspections, retention and delete

**What it does.** Lists your inspections in this browser, keeps them for a limited time, and deletes one on request.

**When to use it.** To return to an earlier inspection, or to remove one now.

**How to use it.**

1. Open **Saved inspections** at the bottom of the page and select an inspection.
2. To remove the open inspection, select **Delete inspection**, then **Confirm deletion**. Choose **Cancel** to keep it.

**What you see.** Each saved inspection with its date, a short id and its status.

![The saved inspections list](media/history.png)

**How it works.** A random cookie identifies your browser; only its fingerprint is stored, and every inspection is
tied to it, so another browser cannot see yours. Previews expire after 24 hours and findings after 30 days (30
minutes for both in the public demo); deleting removes the inspection, its previews and its reviews at once
([`backend/store/store.py`](../backend/store/store.py)).

**Limits.** Clearing this site's cookies or switching browsers loses access to your saved inspections. The original
photo is never stored.

## How well it works

**What it does.** Shows the measured results inside the app.

**When to use it.** Before you trust a finding, to know how often the detector is right.

**How to use it.** Scroll to **How well it works** at the bottom of the page.

**What you see.** For real shelves: average precision, precision, recall, false positives per photo and the median
time per photo, measured on 120 held-out store photos. Below that, the older results on drawn test shelves, labelled
as synthetic.

![The How well it works panel](media/evaluation.png)

**How it works.** The numbers come from `data/results/`, written by the evaluation tools; the
[evaluation page](evaluation.md) explains each one.

**Limits.** The real-shelf numbers come from one public dataset of well-stocked store shelves; your shelves may
differ. The panel shows results for the detector setting the app uses.
