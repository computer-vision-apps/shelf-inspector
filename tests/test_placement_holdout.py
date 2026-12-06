"""Independent placement labels are scored across complete photos, including unflagged facings."""

import pytest

from tools.placement_holdout import Holdout, freeze, score

H1 = "1" * 64
H2 = "2" * 64
H3 = "3" * 64


def capture(digest=H1, bay="bay-a"):
    return {"sha256": digest, "bay": bay, "captured_on": "2026-12-02", "source": "Consented shelf photo",
            "rights": "Private evaluation permitted", "layout_id": "test-layout", "layout_sha256": H3}


def photo(digest=H1, faces=None):
    return {"sha256": digest, "labeler": "reviewer-a", "blind": True, "facings": faces or []}


def facing(left, observed, expected="pantry"):
    return {"box": [left, 0, left + 10, 10], "observed": observed, "expected": expected}


def product(left):
    return {"source_polygon": [[left, 0], [left + 10, 0], [left + 10, 10], [left, 10]], "score": 0.8}


def export(digest, products, flags):
    return {"planogram": "test-layout", "detector": "owlv2-zero-shot",
            "frames": [{"sha256": digest, "width": 160, "height": 120, "products": [product(x) for x in products],
                        "findings": [{"kind": "misplaced", **product(x)} for x in flags]}]}


def test_full_photo_confusion_counts_duplicates_abstentions_and_empty_photos():
    holdout = Holdout.model_validate({"version": 1, "frozen_on": "2026-12-03",
                                     "captures": [capture(), capture(H2, "bay-b")]})
    labels = [photo(faces=[facing(0, "drinks"), facing(20, "pantry"), facing(40, "snacks"),
                           facing(60, "pantry"), facing(80, None), facing(100, "pantry", "other"),
                           facing(120, "drinks")]), photo(H2)]
    exports = [export(H1, [0, 0, 20, 40, 60, 80, 100, 145], [0, 20, 80, 145]), export(H2, [], [])]
    result = score(holdout, labels, exports)
    assert result["photos"] == 2
    assert result["facings"] == 7
    assert result["overall"] == {
        "tp": 1, "fp": 1, "tn": 1, "fn": 1, "abstain_violation": 2, "abstain_compliant": 0,
    }
    assert result["by_observed_category"]["drinks"]["abstain_violation"] == 1
    assert result["by_observed_category"]["pantry"]["abstain_violation"] == 1
    assert result["unmatched_flags"] == 1
    assert result["ignored_facings"] == 1
    assert result["precision"] == 1 / 3
    assert result["recall"] == 1 / 4


def test_freeze_refuses_to_replace_a_manifest_and_rejects_previously_used_bytes(tmp_path):
    path = tmp_path / "frozen.json"
    holdout = Holdout.model_validate({"version": 1, "frozen_on": "2026-12-03", "captures": [capture()]})
    with pytest.raises(ValueError, match="already used"):
        freeze(holdout, path, used={H1})
    assert not path.exists()
    freeze(holdout, path, used=set())
    assert Holdout.model_validate_json(path.read_text()) == holdout
    with pytest.raises(FileExistsError):
        freeze(holdout, path, used=set())


def test_score_requires_every_frozen_photo_once_and_blind_labels():
    holdout = Holdout.model_validate({"version": 1, "frozen_on": "2026-12-03", "captures": [capture()]})
    with pytest.raises(ValueError, match="exactly once"):
        score(holdout, [], [export(H1, [], [])])
    with pytest.raises(ValueError, match="exactly once"):
        score(holdout, [photo(), photo()], [export(H1, [], [])])
    with pytest.raises(ValueError, match="blind"):
        score(holdout, [photo() | {"blind": False}], [export(H1, [], [])])
    with pytest.raises(ValueError, match="layout"):
        score(holdout, [photo()], [export(H1, [], []) | {"planogram": "other-layout"}])
    assert score(holdout, [photo()], [export(H1, [], [])])["recall"] is None
