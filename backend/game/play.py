"""City-scale scoring and transactional round transitions."""

import math
from random import SystemRandom

from django.contrib.gis.db.models.functions import Distance
from django.contrib.gis.geos import Point
from django.db import transaction
from django.db.models import Count
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from .models import City, Deck, Game, Mode, Photo, Round
from .regions import COUNTRIES, region_of

rng = SystemRandom()
LENGTH = 5
PENALTY = 250
LEVELS = {"easy": 0.26, "standard": 0.16, "hard": 0.08}


def playable_cities():
    ids = Photo.objects.playable().values("city").annotate(n=Count("pk")).filter(n__gte=LENGTH)
    return City.objects.filter(pk__in=ids.values("city")).order_by("name", "pk")


def cities_in_area(area: int):
    cities = playable_cities()
    if area == -1:
        return cities
    if area == 0:
        return cities.filter(country="RU")
    if area in COUNTRIES:
        ids = [c.pk for c in cities.only("country", "center") if region_of(c) == area]
        return City.objects.filter(pk__in=ids)
    return cities.filter(pk=area)


def draw(area: int, count: int):
    # Rotate countries before reusing one, even when one has many more cities.
    cities = list(cities_in_area(area).values_list("country", "pk"))
    rng.shuffle(cities)
    groups: dict[str, list[int]] = {}
    for country, pk in cities:
        groups.setdefault(country, []).append(pk)
    choices: list[int] = []
    while groups and len(choices) < count:
        countries = list(groups)
        rng.shuffle(countries)
        for country in countries:
            choices.append(groups[country].pop())
            if not groups[country]:
                del groups[country]
    if not choices:
        raise ValidationError("Insufficient approved photographs in this area.")
    selected: list[int] = []
    for i in range(count):
        photos = (
            Photo.objects.playable()
            .filter(city_id=choices[i % len(choices)])
            .exclude(pk__in=selected)
        )
        options = list(photos.values_list("pk", flat=True))
        selected.append(rng.choice(options))
    return selected


@transaction.atomic
def start(*, area=0, mode="classic", level="standard", challenge=None):
    if challenge:
        deck = Deck.objects.exclude(mode=Mode.PRACTICE).filter(pk=challenge).first()
        if not deck:
            raise NotFound("Challenge not found.")
    elif mode == Mode.DAILY:
        deck, _ = Deck.objects.get_or_create(
            area=area,
            day=timezone.localdate(),
            level=level,
            defaults={"mode": mode, "photos": lambda: draw(area, LENGTH)},
        )
    else:
        deck = Deck.objects.create(
            area=area,
            mode=mode,
            level=level,
            photos=draw(area, 1 if mode == Mode.PRACTICE else LENGTH),
        )
    if Photo.objects.playable().filter(pk__in=deck.photos).count() != len(deck.photos):
        raise ValidationError("This challenge contains an unavailable photo.")
    game = Game.objects.create(deck=deck)
    return Round.objects.create(game=game, number=1, photo_id=deck.photos[0])


def hint_radius(city: City) -> int:
    return round(city.radius * 0.165)


def hint(turn: Round):
    if turn.guess:
        raise ValidationError("Round already scored.")
    if not turn.hint:
        location = turn.photo.point
        angle = rng.random() * math.tau
        offset = hint_radius(turn.photo.city) * math.sqrt(rng.random()) * 0.9 / 111320
        turn.hint = Point(
            location.x + math.cos(angle) * offset / math.cos(math.radians(location.y)),
            location.y + math.sin(angle) * offset,
            srid=4326,
        )
        turn.save(update_fields=["hint"])


def points(metres: float, radius: int, level: str, used_hint: bool) -> int:
    return max(
        0,
        round(5000 * math.exp(-max(0, metres - 15) / (radius * LEVELS[level])))
        - (PENALTY if used_hint else 0),
    )


def guess(turn: Round, lat: float, lon: float):
    if turn.guess:
        return
    turn.guess = Point(lon, lat, srid=4326)
    turn.distance = (
        Photo.objects.filter(pk=turn.photo_id)
        .annotate(d=Distance("point", turn.guess))
        .values_list("d", flat=True)
        .get()
        .m
    )
    turn.score = points(
        turn.distance, turn.photo.city.radius, turn.game.deck.level, bool(turn.hint)
    )
    turn.game.score += turn.score
    turn.save(update_fields=["guess", "distance", "score"])
    turn.game.save(update_fields=["score"])


def advance(turn: Round):
    if not turn.guess:
        raise ValidationError("Submit a guess first.")
    game = turn.game
    if game.deck.mode == Mode.PRACTICE:
        # Materialize city IDs so PostGIS does not recount each city for every photo.
        city_ids = list(cities_in_area(game.deck.area).values_list("pk", flat=True))
        pool = list(
            Photo.objects.playable().filter(city_id__in=city_ids).values_list("pk", flat=True)
        )
        recent = set(
            game.rounds.order_by("-number").values_list("photo_id", flat=True)[
                : max(1, len(pool) - 1)
            ]
        )
        choices = [pk for pk in pool if pk not in recent]
        if not choices:
            raise ValidationError("No further photos available.")
        photo_id = rng.choice(choices)
    elif game.number < LENGTH:
        photo_id = game.deck.photos[game.number]
    else:
        raise ValidationError("Game complete.")
    if not Photo.objects.playable().filter(pk=photo_id).exists():
        raise ValidationError("Next photograph unavailable. Start a new game.")
    game.number += 1
    game.save(update_fields=["number"])
    return Round.objects.create(game=game, number=game.number, photo_id=photo_id)
