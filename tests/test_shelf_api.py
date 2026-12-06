"""The real-photo path through the HTTP API: upload, detection, rows, gaps, review and export."""

import base64

import cv2
import numpy as np


def shelf_photo():
    """Two rows of bright 'products' with one missing in the top row: a single obvious gap."""
    image = np.full((600, 1200, 3), 70, np.uint8)
    for row_top in (80, 360):
        for index, left in enumerate(range(60, 1100, 130)):
            if row_top == 80 and index in (3, 4):
                continue  # products 4 and 5 are missing: the gap runs from x=420 to x=710
            image[row_top:row_top + 150, left:left + 100] = 235
    ok, data = cv2.imencode(".png", image)
    assert ok
    return base64.b64encode(data.tobytes()).decode(), image.shape


def start(client, payload):
    status, body = client.call("/api/v1/shelf-inspections", "POST", payload)
    assert status == 202, body
    return client.wait(body["id"])


def test_an_uploaded_photo_yields_products_rows_and_a_reviewable_gap(shelf_client):
    image, (height, width, _) = shelf_photo()
    corners = [[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]]
    report = start(shelf_client, {"detector": "owlv2-zero-shot", "planogram": "none", "authorized": True,
                                  "before": {"image": image, "corners": corners}})
    assert report["status"] == "ready", report
    frame = report["frames"][0]
    assert frame["rows"] == 2
    assert len(frame["products"]) == 14
    gaps = [finding for finding in frame["findings"] if finding["kind"] == "gap" and finding["row"] == 0]
    assert len(gaps) == 1
    x_values = [point[0] for point in gaps[0]["source_polygon"]]
    assert min(x_values) == 420
    assert max(x_values) == 710
    assert report["comparison"] == []
    status, reviewed = shelf_client.call(f"/api/v1/shelf-inspections/{report['id']}/findings/{gaps[0]['id']}",
                                         "PATCH", {"version": 0, "action": "accept", "reason": "confirmed"})
    assert status == 200
    status, exported = shelf_client.call(f"/api/v1/shelf-inspections/{report['id']}/export")
    assert status == 200
    assert exported["frames"][0]["summary"]["reviewed"] == 1
    assert reviewed["detector"] == "owlv2-zero-shot"


def test_a_marked_shelf_region_is_straightened_and_mapped_back(shelf_client):
    image, (_, width, _) = shelf_photo()
    corners = [[40, 60], [width - 41, 60], [width - 41, 260], [40, 260]]
    report = start(shelf_client, {"detector": "owlv2-zero-shot", "planogram": "none", "authorized": True,
                                  "before": {"image": image, "corners": corners}})
    frame = report["frames"][0]
    assert frame["forward"] is not None
    assert frame["rectified_size"] == [1119, 200]
    gap = next(finding for finding in frame["findings"] if finding["kind"] == "gap" and finding["row"] >= 0)
    x_values = [point[0] for point in gap["source_polygon"]]
    assert abs(min(x_values) - 420) <= 2
    assert abs(max(x_values) - 710) <= 2


def test_sample_photos_and_detector_pairing_are_validated(shelf_client):
    report = start(shelf_client, {"detector": "owlv2-zero-shot", "planogram": "none", "sample": "shelf-drinks"})
    assert report["status"] == "ready"
    assert report["frames"][0]["license"] == "CC BY-SA 4.0"
    status, body = shelf_client.call("/api/v1/shelf-inspections", "POST",
                                     {"detector": "brightness-v1", "planogram": "demo-3-v1", "sample": "shelf-drinks"})
    assert (status, body["code"]) == (422, "invalid-request")
    status, body = shelf_client.call("/api/v1/shelf-inspections", "POST",
                                     {"detector": "owlv2-zero-shot", "planogram": "demo-3-v1", "sample": "glare"})
    assert status == 422


def test_the_product_detector_reports_missing_models(tmp_path):
    from conftest import Client, serve

    from backend.api.app import create_app
    from backend.inspection.shelf import ShelfModels

    app = create_app(tmp_path / "db.sqlite3", ShelfModels(tmp_path / "no-models", 1))
    server, thread, listener = serve(app)
    try:
        client = Client(listener.getsockname()[1])
        status, catalog = client.call("/api/v1/catalog")
        assert catalog["models_available"] is False
        status, body = client.call("/api/v1/shelf-inspections", "POST",
                                   {"detector": "owlv2-zero-shot", "planogram": "none", "sample": "shelf-drinks"})
        assert (status, body["code"]) == (503, "models-missing")
        status, body = client.call("/api/v1/shelf-inspections", "POST",
                                   {"detector": "brightness-v1", "sample": "glare"})
        assert status == 202
    finally:
        server.should_exit = True
        thread.join(5)
        listener.close()


def test_a_planogram_turns_unexpected_looking_products_into_misplaced_findings(shelf_client):
    image, (height, width, _) = shelf_photo()
    corners = [[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]]
    report = start(shelf_client, {"detector": "owlv2-zero-shot", "planogram": "household-bay-demo",
                                  "authorized": True, "before": {"image": image, "corners": corners}})
    assert report["planogram"] == "household-bay-demo"
    frame = report["frames"][0]
    misplaced = [finding for finding in frame["findings"] if finding["kind"] == "misplaced"]
    # Bright products embed as "household". The demo layout expects snacks on the top band, so those are flagged;
    # the bottom bands expect household and stay quiet.
    assert misplaced
    assert {finding["matched_category"] for finding in misplaced} == {"household"}
    assert {finding["category"] for finding in misplaced} <= {"snacks", "drinks"}
    assert frame["summary"]["possibly_misplaced"] == len(misplaced)
    route = f"/api/v1/shelf-inspections/{report['id']}/findings/{misplaced[0]['id']}"
    status, reviewed = shelf_client.call(route, "PATCH", {"version": 0, "action": "accept", "reason": "confirmed",
                                                          "observed_category": "household"})
    assert status == 200
    first = next(f for f in reviewed["frames"][0]["findings"] if f["id"] == misplaced[0]["id"])
    assert first["category_mismatch"] is True
    status, _ = shelf_client.call("/api/v1/shelf-inspections", "POST",
                                     {"detector": "owlv2-zero-shot", "planogram": "no-such-layout",
                                      "sample": "shelf-drinks"})
    assert status == 422
