from urllib.parse import parse_qs, urlsplit

import pytest

from game.management.commands.coverage import measure
from game.mapillary_tiles import _points, center_tile
from game.providers import mapillary360, mapillary_boxes


def test_survey_excludes_duplicates_and_nearby_locations():
    rows = [
        ("a", 39, 51, True),
        ("a", 39, 51, True),
        ("b", 39.0001, 51, False),
        ("c", 39.02, 51, False),
        ("d", 39, 52, True),
    ]
    assert measure({"latitude": 51, "longitude": 39}, rows) == (3, 1, 2)


def test_mapillary_index_excludes_tile_buffer():
    assert center_tile(51.66833, 39.19204) == (9975, 5436)
    # Point with tag is_pano=true followed by a buffered point at x=-1.
    layer = bytes.fromhex(
        "0a05696d616765 1a0769735f70616e6f 22023801 "
        "120b 12020000 1801 2203090204 120b 12020000 1801 2203090104"
    )
    assert list(_points(bytes([26, len(layer)]) + layer)) == [(1 / 4096, 2 / 4096, True)]
    with pytest.raises(ValueError):
        list(_points(b"\x1a\x7f"))


def test_mapillary_search_spreads_budget_and_filters_panos(city, settings, monkeypatch):
    settings.MAPILLARY_TOKEN = "dummy"
    boxes = mapillary_boxes(city)
    assert max(x2 for _, _, x2, _ in boxes) > city.center.x + 0.1
    assert all(max(x2 - x, y2 - y) <= 0.010000001 for x, y, x2, y2 in boxes)
    seen = set()

    def mock(url, hosts, token):
        query = parse_qs(urlsplit(url).query)
        assert token == "dummy" and token not in url and query["is_pano"] == ["true"]
        seen.add(query["bbox"][0])
        return {
            "data": [
                dict(
                    id=123,
                    geometry={"coordinates": [39, 51]},
                    creator={"username": "test"},
                    captured_at=1000,
                    is_pano=True,
                    thumb_original_url="https://scontent.xx.fbcdn.net/example",
                )
            ]
        }

    monkeypatch.setattr("game.providers.fetch", mock)
    monkeypatch.setattr("game.providers.time.sleep", lambda n: None)
    assert all(item["panorama"] for item in mapillary360(city, 3))
    assert len(seen) == 3
