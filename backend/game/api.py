from django.conf import settings
from django.contrib.gis.geos import Point
from django.db import transaction
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiResponse, OpenApiTypes, extend_schema
from rest_framework import serializers as s
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from . import play
from .models import Game, Level, Mode, Photo, Round
from .regions import AREA_HELP, region_of


class CityInfo(s.Serializer):
    id = s.IntegerField()
    name = s.CharField()
    country = s.CharField()
    region = s.IntegerField(allow_null=True)
    center = s.ListField(child=s.FloatField())
    radius = s.IntegerField()


class Catalog(s.Serializer):
    cities = CityInfo(many=True)
    tiles = s.DictField(child=s.CharField())


class Start(s.Serializer):
    area = s.IntegerField(
        min_value=-7,
        required=False,
        help_text=AREA_HELP,
    )
    mode = s.ChoiceField(choices=Mode.choices, required=False)
    level = s.ChoiceField(choices=Level.choices, required=False)
    challenge = s.UUIDField(required=False)


class Guess(s.Serializer):
    lat = s.FloatField(min_value=-90, max_value=90)
    lon = s.FloatField(min_value=-180, max_value=180)

    def validate(self, attrs):
        if not (-90 <= attrs["lat"] <= 90 and -180 <= attrs["lon"] <= 180):
            raise s.ValidationError("Invalid coordinates.")
        return attrs


class Result(s.Serializer):
    number = s.IntegerField()
    city = s.CharField()
    distance = s.FloatField()
    score = s.IntegerField()
    actual = s.ListField(child=s.FloatField())
    guess = s.ListField(child=s.FloatField())


class Turn(s.Serializer):
    game = s.UUIDField()
    area = s.IntegerField()
    number = s.IntegerField()
    score = s.IntegerField()
    mode = s.CharField()
    level = s.CharField()
    city = CityInfo()
    image = s.CharField()
    panorama = s.BooleanField()
    credits = s.DictField(child=s.CharField())
    district = s.CharField(allow_blank=True)
    hint = s.ListField(
        child=s.FloatField(), allow_null=True, help_text="Latitude, longitude, radius in metres"
    )
    result = Result(allow_null=True)
    summary = Result(many=True, allow_null=True)
    challenge = s.UUIDField(allow_null=True)


def coords(p: Point):
    return [p.y, p.x]


def city_info(city):
    return dict(
        id=city.pk,
        name=city.name,
        country=city.country,
        region=region_of(city),
        center=coords(city.center),
        radius=city.radius,
    )


def result(turn):
    return dict(
        number=turn.number,
        city=turn.photo.city.name,
        distance=round(turn.distance, 1),
        score=turn.score,
        actual=coords(turn.photo.point),
        guess=coords(turn.guess),
    )


def state(turn):
    game = turn.game
    photo = turn.photo
    summary = None
    if turn.guess and game.deck.mode != Mode.PRACTICE and turn.number == play.LENGTH:
        summary = [result(t) for t in game.rounds.select_related("photo__city").order_by("number")]
    return Response(
        dict(
            game=game.id,
            area=game.deck.area,
            number=turn.number,
            mode=game.deck.mode,
            level=game.deck.level,
            score=game.score,
            city=city_info(photo.city),
            image=f"/api/v1/games/{game.id}/{turn.number}/image/",
            panorama=photo.panorama,
            credits=dict(
                author=photo.author,
                license=photo.license_name,
                license_url=photo.license_url,
                source=photo.source,
                provider=photo.provider,
            ),
            district=photo.district if turn.hint else "",
            hint=[*coords(turn.hint), play.hint_radius(photo.city)] if turn.hint else None,
            result=result(turn) if turn.guess else None,
            summary=summary,
            challenge=game.deck_id if game.deck.mode != Mode.PRACTICE else None,
        )
    )


class Cities(APIView):
    @extend_schema(responses=Catalog)
    def get(self, request):
        return Response(
            dict(cities=[city_info(c) for c in play.playable_cities()], tiles=settings.TILES)
        )


class StartRate(AnonRateThrottle):
    scope = "start"


class Games(APIView):
    throttle_classes = [StartRate]

    @extend_schema(request=Start, responses=Turn)
    def post(self, request):
        data = Start(data=request.data)
        data.is_valid(raise_exception=True)
        return state(play.start(**data.validated_data))


class Action(APIView):
    action = ""

    @transaction.atomic
    def update(self, request, game_id, number):
        game = get_object_or_404(Game.objects.select_for_update(), pk=game_id)
        if number > game.number:
            raise NotFound()
        turn = get_object_or_404(
            Round.objects.select_related("photo__city"), game=game, number=number
        )
        turn.game = game
        if number != game.number:
            if self.action == "guess" and turn.guess:
                return state(turn)
            if self.action == "next" and game.number == number + 1:
                return state(game.rounds.get(number=game.number))
            raise ValidationError("This round is closed.")
        if not Photo.objects.playable().filter(pk=turn.photo_id).exists():
            raise ValidationError("Photo withdrawn. Start a new game.")
        if self.action == "guess":
            data = Guess(data=request.data)
            data.is_valid(raise_exception=True)
            play.guess(turn, **data.validated_data)
        elif self.action == "hint":
            play.hint(turn)
        else:
            turn = play.advance(turn)
        return state(turn)


class Submit(Action):
    action = "guess"

    @extend_schema(request=Guess, responses=Turn)
    def post(self, request, game_id, number):
        return self.update(request, game_id, number)


class Hint(Action):
    action = "hint"

    @extend_schema(request=None, responses=Turn)
    def post(self, request, game_id, number):
        return self.update(request, game_id, number)


class Next(Action):
    action = "next"

    @extend_schema(request=None, responses=Turn)
    def post(self, request, game_id, number):
        return self.update(request, game_id, number)


def photo_path(photo):
    return settings.MEDIA_ROOT / (photo.digest + ".jpg")


class CreditTitle(APIView):
    @extend_schema(responses=OpenApiTypes.STR)
    def get(self, request, game_id, number):
        """Read the original title on demand. It may name the location."""
        photo = get_object_or_404(
            Photo.objects.playable(), round__game_id=game_id, round__number=number
        )
        return Response(photo.title)


class ImageView(APIView):
    @extend_schema(responses={(200, "image/jpeg"): OpenApiResponse(OpenApiTypes.BINARY)})
    def get(self, request, game_id, number):
        photo = get_object_or_404(
            Photo.objects.playable(), round__game_id=game_id, round__number=number
        )
        try:
            stream = photo_path(photo).open("rb")
        except FileNotFoundError as e:
            Photo.objects.filter(pk=photo.pk).update(available=False)
            raise NotFound("Image unavailable.") from e
        response = FileResponse(stream, content_type="image/jpeg", filename="round.jpg")
        response["Cache-Control"] = "private, no-store"
        return response
