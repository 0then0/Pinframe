import pytest
from django.contrib.gis.geos import Point

from game.models import Game, Photo, Round
from game.play import points

BASE = "/api/v1/games/"


def start(api, city, **values):
    response = api.post(BASE, {"area": city.pk, **values}, format="json")
    assert response.status_code == 200, response.content
    return response.json()


def test_full_game_and_retry(api, city):
    turn = start(api, city)
    seen = set()
    for number in range(1, 6):
        assert turn["number"] == number
        assert turn["result"] is None and turn["hint"] is None
        assert "Secret street" not in str(turn) and "51.68" not in str(turn)
        url = turn["image"].removesuffix("image/")
        actual = Round.objects.get(game_id=turn["game"], number=number).photo
        seen.add(actual.pk)
        assert api.post(url + "next/", {}, format="json").status_code == 400
        data = {"lat": actual.point.y, "lon": actual.point.x}
        solved = api.post(url + "guess/", data, format="json").json()
        assert solved["result"]["distance"] == 0 and solved["score"] == 5000 * number
        assert api.post(url + "guess/", {"lat": 0, "lon": 0}, format="json").json() == solved
        if number < 5:
            turn = api.post(url + "next/", {}, format="json").json()
    assert len(seen) == 5 and len(solved["summary"]) == 5
    assert api.post(url + "next/", {}, format="json").status_code == 400


def test_geodesic_and_hint(api, city):
    turn = start(api, city)
    url = turn["image"].removesuffix("image/")
    actual = Round.objects.get(game_id=turn["game"]).photo.point
    hint = api.post(url + "hint/", {}, format="json").json()["hint"]
    assert hint == api.post(url + "hint/", {}, format="json").json()["hint"]
    assert hint[:2] != [actual.y, actual.x]
    assert Photo.objects.filter(
        point=actual, point__dwithin=(Point(hint[1], hint[0], srid=4326), hint[2])
    ).exists()
    assert api.post(url + "guess/", {"lat": 91, "lon": 0}, format="json").status_code == 400
    result = api.post(
        url + "guess/", {"lat": actual.y + 0.01, "lon": actual.x}, format="json"
    ).json()["result"]
    assert 1111 < result["distance"] < 1114
    assert result["score"] == pytest.approx(points(1112.6, 10000, "standard", False) - 250, abs=2)
    assert points(1000, 10000, "easy", False) > points(1000, 10000, "hard", False)
    assert api.post(url + "hint/", {}, format="json").status_code == 400


def test_daily_and_shared_decks(api, city):
    a = start(api, city, mode="daily")
    b = start(api, city, mode="daily")
    assert a["challenge"] == b["challenge"] and a["game"] != b["game"]
    c = api.post(BASE, {"challenge": a["challenge"]}, format="json").json()
    assert Game.objects.get(pk=c["game"]).deck_id == Game.objects.get(pk=a["game"]).deck_id
    assert api.get(a["image"].replace("/1/", "/2/")).status_code == 404


def test_practice_cycles(api, city):
    t = start(api, city, mode="practice")
    for _ in range(6):
        url = t["image"].removesuffix("image/")
        api.post(url + "guess/", {"lat": 51, "lon": 39}, format="json")
        t = api.post(url + "next/", {}, format="json").json()
    assert t["number"] == 7 and t["summary"] is None and not t["challenge"]
    assert len(set(Round.objects.order_by("number").values_list("photo_id", flat=True)[:5])) == 5


def test_coverage_filters_withdrawn_and_outside(api, city):
    assert len(api.get("/api/v1/cities/").json()["cities"]) == 1
    photo = Photo.objects.first()
    photo.point = Point(0, 0, srid=4326)
    photo.save()
    assert not api.get("/api/v1/cities/").json()["cities"]
    assert api.post(BASE, {}, format="json").status_code == 400


def test_missing_image_deactivates_location(api, city):
    t = start(api, city)
    assert api.get(t["image"]).status_code == 404
    assert not api.get("/api/v1/cities/").json()["cities"]


def test_start_limit(api, city):
    for _ in range(15):
        start(api, city)
    assert api.post(BASE, {}, format="json").status_code == 429


def test_russia_rotates_cities_and_hides_insufficient_coverage(city, api):
    from game.models import City

    for i in range(1, 6):
        other = City.objects.create(name=f"Area {i}", center=Point(39.2 + i, 51.67, srid=4326))
        for photo in Photo.objects.filter(city=city):
            photo.pk = None
            photo.city = other
            photo.point.x += i
            photo.external_id = f"{i}-{photo.external_id}"
            photo.digest = photo.external_id
            photo.save()
    game = api.post(BASE, {}, format="json").json()
    deck = Game.objects.get(pk=game["game"]).deck
    assert Photo.objects.filter(pk__in=deck.photos).values("city").distinct().count() == 5


def test_world_and_russia_are_separate_daily_and_practice_pools(city, api):
    from game.models import City

    for i, country in enumerate(["JP", "BR", "FR", "AU", "JP"], 1):
        other = City.objects.create(name=f"City {i}", country=country, center=city.center)
        for photo in Photo.objects.filter(city=city):
            photo.pk = None
            photo.city = other
            photo.external_id = f"{i}-{photo.external_id}"
            photo.digest = photo.external_id
            photo.save()
    world = api.post(BASE, {"area": -1, "mode": "daily"}, format="json").json()
    local = api.post(BASE, {"area": 0, "mode": "daily"}, format="json").json()
    assert world["area"] == -1 and local["area"] == 0
    assert local["challenge"] != world["challenge"]
    assert local["city"]["country"] == "RU"
    replay = api.post(BASE, {"challenge": world["challenge"]}, format="json").json()
    assert replay["area"] == -1 and replay["city"] == world["city"]
    deck = Game.objects.get(pk=world["game"]).deck
    countries = Photo.objects.filter(pk__in=deck.photos).values_list("city__country", flat=True)
    assert set(countries) == {"RU", "JP", "BR", "FR", "AU"}
    for region, expected in [(-2, {"RU", "FR"}), (-3, {"JP"}), (-6, {"BR"}), (-7, {"AU"})]:
        data = api.post(BASE, {"area": region, "mode": "daily"}, format="json").json()
        assert data["city"]["region"] == data["area"] == region
        photos = Game.objects.get(pk=data["game"]).deck.photos
        assert (
            set(Photo.objects.filter(pk__in=photos).values_list("city__country", flat=True))
            == expected
        )
    assert api.post(BASE, {"area": -8}, format="json").status_code == 400
    practice = api.post(BASE, {"mode": "practice", "area": 0}, format="json").json()
    for _ in range(5):
        url = practice["image"].removesuffix("image/")
        api.post(url + "guess/", {"lat": 51, "lon": 39}, format="json")
        practice = api.post(url + "next/", {}, format="json").json()
        assert practice["city"]["country"] == "RU"


def test_russia_spans_europe_and_asia(city):
    from game.play import cities_in_area

    assert cities_in_area(-2).filter(pk=city.pk).exists()
    city.center.x = 82.93
    city.save()
    for photo in city.photo_set.all():
        photo.point.x += 82.93 - 39.2
        photo.save()
    assert not cities_in_area(-2).exists()
    assert cities_in_area(-3).filter(pk=city.pk).exists()
    assert cities_in_area(0).filter(pk=city.pk).exists()
