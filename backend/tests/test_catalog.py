import json
from io import BytesIO

import pytest
from django.conf import settings
from django.core.management import call_command
from PIL import Image, UnidentifiedImageError

from game import catalog, download
from game.commons import candidate
from game.models import Photo
from game.play import playable_cities
from game.providers import mapillary


@pytest.mark.django_db
def test_demo_is_replayable_and_attributed(api):
    call_command("catalog", "--demo")
    count = len(json.loads((settings.BASE_DIR / "data/demo.json").read_text()))
    assert Photo.objects.playable().count() == count
    cities = set(Photo.objects.values_list("city_id", flat=True))
    assert len(cities) >= 30
    assert set(playable_cities().values_list("pk", flat=True)) == cities
    assert not Photo.objects.filter(provider="mapillary").exclude(remote_url="").exists()
    assert set(Photo.objects.filter(panorama=True).values_list("provider", flat=True)) == {
        "commons",
        "mapillary",
        "panoramax",
    }
    for photo in Photo.objects.all():
        assert photo.author and photo.license_url and photo.source
        with Image.open(settings.MEDIA_ROOT / (photo.digest + ".jpg")) as image:
            assert not image.getexif()
            image.verify()
    t = api.post("/api/v1/games/", {}, format="json").json()
    assert api.get(t["image"])["Content-Type"] == "image/jpeg"
    photo = Photo.objects.first()
    photo.status = "removed"
    photo.save()
    call_command("catalog", "--demo")
    assert Photo.objects.count() == count and Photo.objects.playable().count() == count - 1


def test_fallback_idempotent_and_pending(city, monkeypatch):
    def offline(*args):
        raise OSError()

    item = json.loads((settings.BASE_DIR / "data/demo.json").read_text())[0]
    item.pop("city")
    item.update(lat=51.67, lon=39.21)
    payload = (settings.BASE_DIR / "data/photos" / (item["external_id"] + ".jpg")).read_bytes()
    monkeypatch.setattr(catalog, "fetch", lambda *a, **kw: payload)
    monkeypatch.setattr(catalog.time, "sleep", lambda n: None)
    monkeypatch.setitem(catalog.PROVIDERS, "broken", offline)
    monkeypatch.setitem(catalog.PROVIDERS, "fixture", lambda *args: [item])
    run = catalog.ingest(city, 3, ["broken", "fixture"])
    assert "unavailable" in run.notes and run.added == 1
    assert Photo.objects.get(external_id=item["external_id"]).status == "pending"
    assert catalog.ingest(city, 3, ["fixture"]).added == 0
    assert not catalog.store(city, {**item, "external_id": "elsewhere", "lat": -20})


@pytest.mark.parametrize(
    "url",
    [
        "http://thumb.wikimedia.org/a",
        "https://127.0.0.1/a",
        "https://thumb.wikimedia.org@evil.example/a",
    ],
)
def test_untrusted_url(url):
    with pytest.raises(ValueError):
        download.fetch(url, download.IMAGE_HOSTS["commons"])


def test_private_dns_and_malformed(monkeypatch):
    monkeypatch.setattr(
        download.socket,
        "getaddrinfo",
        lambda *a, **kw: [(None, None, None, None, ("169.254.169.254", 443))],
    )
    with pytest.raises(ValueError, match="Non-public"):
        download.fetch("https://thumb.wikimedia.org/a", download.IMAGE_HOSTS["commons"])
    with pytest.raises(UnidentifiedImageError):
        download.sanitize(b"bad")
    with pytest.raises(ValueError):
        download.sanitize(b"x" * (download.MAX_SIZE + 1))
    out = BytesIO()
    Image.new("RGB", (1024, 700)).save(out, "JPEG", exif=b"Exif\x00\x00private")
    assert b"private" not in download.sanitize(out.getvalue())


def test_subject_is_not_camera():
    page = {
        "imageinfo": [{}],
        "revisions": [{"slots": {"main": {"content": "{{Object location|1|2}}"}}}],
    }
    assert candidate(page) is None


def test_mapillary_normalization(city, settings, monkeypatch):
    settings.MAPILLARY_TOKEN = "dummy"

    def mock(url, hosts, token):
        assert token == "dummy" and token not in url
        return {
            "data": [
                dict(
                    id="55",
                    creator={"username": "test"},
                    geometry={"coordinates": [39.21, 51.67]},
                    captured_at=1700000000000,
                    thumb_1024_url="https://scontent.xx.fbcdn.net/example",
                )
            ]
        }

    monkeypatch.setattr("game.providers.fetch", mock)
    item = next(mapillary(city, 1))
    assert item["lat"] == 51.67 and item["lon"] == 39.21 and item["author"] == "test"


def test_scheduled_refresh_is_opt_in(city, monkeypatch):
    calls = []

    def provider(area, limit):
        calls.append((area.pk, limit))
        return []

    monkeypatch.setitem(catalog.PROVIDERS, "commons", provider)
    call_command("catalog", "--scheduled", "--provider", "commons")
    assert not calls
    city.scheduled = True
    city.save()
    call_command("catalog", "--scheduled", "--provider", "commons", "--limit", "10")
    assert calls == [(city.pk, 10)]


def test_reject_redirect_and_respect_retry(monkeypatch):
    from unittest.mock import Mock

    connection = Mock()
    redirect = Mock(status=302)
    busy = Mock(status=429, headers={"Retry-After": "4"})
    delay = Mock()
    connection.getresponse.side_effect = [busy, redirect]
    monkeypatch.setattr(download, "PublicConnection", lambda *a, **kw: connection)
    monkeypatch.setattr(download.time, "sleep", delay)
    with pytest.raises(ValueError, match="302"):
        download.fetch("https://thumb.wikimedia.org/file", download.IMAGE_HOSTS["commons"])
    delay.assert_called_once_with(4)
    assert connection.request.call_count == 2


def test_rate_limit_stops_batch(city, monkeypatch):
    def limited(*_):
        raise download.RateLimited()

    monkeypatch.setitem(catalog.PROVIDERS, "limited", limited)
    providers = ["limited"]
    assert "rate limited" in catalog.ingest(city, 3, providers).notes
    assert not providers


def test_panorama_frame_has_no_metadata():
    data = BytesIO()
    pano = Image.new("RGB", (4000, 2000), "blue")
    pano.paste("red", (1900, 900, 2100, 1100))
    pano.save(data, "JPEG", exif=b"Exif\x00\x00")
    with Image.open(BytesIO(download.sanitize(data.getvalue(), panorama=True))) as frame:
        assert frame.size == (1280, 960)
        assert not frame.getexif()
        assert frame.getpixel((640, 480))[0] > 230
        assert frame.getpixel((50, 50))[2] > 230
    data = BytesIO()
    Image.new("RGB", (4000, 1600)).save(data, "JPEG")
    with pytest.raises(ValueError):
        download.sanitize(data.getvalue(), panorama=True)


def test_panoramax_filters_unsupported_images():
    from game.panoramax import candidate

    key = "12345678-1234-4321-8123-123456789abc"
    props = {
        "license": "etalab-2.0",
        "geovisio:visibility": "anyone",
        "geovisio:status": "ready",
        "geovisio:producer": "Test",
        "datetime": "2024-01-01T10:00:00Z",
        "updated": "2025-01-01T00:00:00Z",
        "pers:interior_orientation": {"field_of_view": 360},
    }
    item = dict(
        id=key,
        collection=key,
        properties=props,
        geometry={"type": "Point", "coordinates": [39, 51]},
        assets={"hd": {"href": f"https://panoramax.ign.fr/api/pictures/{key}/hd.jpg"}},
    )
    record = candidate(item)
    assert record["lat"] == 51 and record["lon"] == 39 and "2025-01-01" in record["title"]
    for field, value in [
        ("license", "unknown"),
        ("geovisio:visibility", "private"),
        ("pers:interior_orientation", {"field_of_view": 90}),
    ]:
        assert candidate({**item, "properties": {**props, field: value}}) is None

    props["license"] = "CC-BY-SA-4.0"
    assert candidate(item) is None
    item["assets"]["hd"]["href"] = (
        f"https://panoramax.openstreetmap.fr/images/12/34/56/78/{key[9:]}.jpg"
    )
    assert candidate(item)["license_name"] == "CC BY-SA 4.0"
    props["pers:interior_orientation"] = {"field_of_view": 75}
    assert candidate(item) is None
    assert not candidate(item, require_panorama=False)["panorama"]


def test_commons360_requires_camera_and_panorama_metadata():
    meta = {
        "LicenseUrl": "https://creativecommons.org/licenses/by/4.0/",
        "LicenseShortName": "CC BY 4.0",
        "GPSLatitude": "55.8",
        "GPSLongitude": "49.1",
        "Artist": "Test",
    }
    revision = {"content": "{{Location dec|55.8|49.1}} {{Pano360}}"}
    page = {
        "pageid": 123,
        "title": "File:Scene.jpg",
        "revisions": [{"slots": {"main": revision}}],
        "imageinfo": [
            {
                "mime": "image/jpeg",
                "width": 4000,
                "height": 2000,
                "url": "https://upload.wikimedia.org/file.jpg",
                "extmetadata": {key: {"value": value} for key, value in meta.items()},
            }
        ],
    }
    assert candidate(page) is None
    assert candidate(page, panorama=True)["panorama"]
    revision["content"] = "{{Location dec|55.8|49.1}}"
    assert candidate(page, panorama=True) is None
    revision["content"] = "{{Object location|55.8|49.1}} {{Pano360}}"
    assert candidate(page, panorama=True) is None


def test_panorama_storage_rejects_untrusted_redirect(monkeypatch):
    from unittest.mock import Mock

    connection = Mock()
    response = connection.getresponse.return_value
    response.status = 302
    response.getheader.return_value = "https://127.0.0.1/image.jpg"
    monkeypatch.setattr(download, "PublicConnection", lambda *a, **kw: connection)
    with pytest.raises(ValueError, match="Invalid provider URL"):
        download.fetch(
            f"https://{download.IGN}/api/pictures/example/hd.jpg",
            download.IMAGE_HOSTS["panoramax"],
            photo=True,
        )
    assert connection.request.call_count == 1


@pytest.mark.parametrize("status", [200, 400])
def test_mapillary_access_diagnostics_and_fallback(city, settings, monkeypatch, status):
    from unittest.mock import Mock

    settings.MAPILLARY_TOKEN = "private"
    connection = Mock()
    response = connection.getresponse.return_value
    response.status = status
    response.headers = {}
    response.read.return_value = (
        b'{"error":{"code":100,"error_subcode":33,"message":"private"}}'
        if status == 400
        else b'{"data":[]}'
    )
    monkeypatch.setattr(download, "PublicConnection", lambda *args, **kwargs: connection)
    fallback = Mock(return_value=[])
    monkeypatch.setitem(catalog.PROVIDERS, "fallback", fallback)
    notes = catalog.ingest(city, 1, ["mapillary", "fallback"]).notes
    assert "private" not in notes and "Client token" in notes
    assert ("100/33" if status == 400 else "no images") in notes
    fallback.assert_called_once_with(city, 1)


def test_regional_mapillary_cdn_is_restricted_to_photos(monkeypatch):
    from unittest.mock import Mock

    connection = Mock()
    response = connection.getresponse.return_value
    response.status = 200
    response.headers.get_content_type.return_value = "image/jpeg"
    response.headers.get.return_value = "4"
    response.read.return_value = b"jpeg"
    monkeypatch.setattr(download, "PublicConnection", lambda *args, **kwargs: connection)
    hosts = download.IMAGE_HOSTS["mapillary"]
    base = "https://scontent-ams2-1.xx.fbcdn.net"
    assert download.fetch(base + "/a.jpg", hosts, photo=True) == b"jpeg"
    with pytest.raises(ValueError):
        download.fetch(base + "/a.jpg", hosts)
    for suffix in [".example.org", "@example.org", ":8080"]:
        with pytest.raises(ValueError):
            download.fetch(base + suffix + "/a.jpg", hosts, photo=True)
    assert connection.request.call_count == 1


def test_international_index_keeps_russian_batch_order(db, monkeypatch):
    places = []

    def probe(city, limit):
        places.append((city.name, city.country))
        return []

    monkeypatch.setitem(catalog.PROVIDERS, "commons", probe)
    for args in [("--city", "2988507"), ("--world",), ("--russia",)]:
        call_command("catalog", *args, "--provider", "commons")
    assert places == [("Paris", "FR"), ("Shanghai", "CN"), ("Moscow", "RU")]


def test_fill_uses_panoramas_first_and_stops_at_target(city, settings, monkeypatch):
    settings.MAPILLARY_TOKEN = "fixture"
    attempts = []

    def source(name):
        def discover(city, limit):
            attempts.append(name)
            return [{"provider": name}]

        return discover

    for name in catalog.PROVIDERS:
        monkeypatch.setitem(catalog.PROVIDERS, name, source(name))
    monkeypatch.setattr(catalog, "store", lambda *args: True)
    call_command("catalog", "--fill", "--target", "5")
    assert attempts == []
    call_command("catalog", "--fill", "--target", "7")
    assert attempts == ["panoramax", "mapillary360"]
    assert city.importrun_set.get().added == 2


def test_fill_rate_limit_skips_other_searches_on_same_service(city, monkeypatch):
    def limited(*_):
        raise download.RateLimited()

    monkeypatch.setitem(catalog.PROVIDERS, "panoramax", limited)
    monkeypatch.setitem(
        catalog.PROVIDERS, "panoramax-all", lambda *_: pytest.fail("retried limited host")
    )
    monkeypatch.setitem(catalog.PROVIDERS, "commons", lambda *_: [])
    providers = ["panoramax", "commons", "panoramax-all"]
    catalog.ingest(city, 3, providers, remaining=10)
    assert providers == ["commons"]
