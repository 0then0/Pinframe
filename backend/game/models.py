import uuid

from django.contrib.gis.db import models
from django.contrib.gis.measure import D
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db.models import F

from .regions import AREA_HELP


class City(models.Model):
    name = models.CharField(max_length=150)
    country = models.CharField(
        max_length=2,
        default="RU",
        validators=[RegexValidator(r"^[A-Z]{2}$")],
        help_text="ISO 3166-1 alpha-2 country code",
    )
    geoname = models.PositiveIntegerField(unique=True, blank=True, null=True)
    center = models.PointField(geography=True)
    radius = models.PositiveIntegerField(
        default=10000,
        validators=[MinValueValidator(500), MaxValueValidator(50000)],
        help_text="Playable radius in metres",
    )
    enabled = models.BooleanField(default=True)
    scheduled = models.BooleanField(
        default=False, help_text="Include in catalog --scheduled updates"
    )
    category = models.CharField(
        max_length=200, blank=True, help_text="Optional Commons fallback category without prefix"
    )

    def __str__(self):
        return self.name


class PhotoQuerySet(models.QuerySet):
    def playable(self):
        return self.filter(
            status="approved",
            available=True,
            city__enabled=True,
            point__dwithin=(F("city__center"), F("city__radius")),
        )


class Photo(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending"
        APPROVED = "approved"
        REJECTED = "rejected"
        REMOVED = "removed"

    city = models.ForeignKey(City, on_delete=models.PROTECT)
    provider = models.CharField(max_length=30)
    panorama = models.BooleanField(default=False, help_text="Perspective frame from a 360° image")
    external_id = models.CharField(max_length=100)
    point = models.PointField(geography=True, help_text="Camera position only")
    accuracy = models.FloatField(null=True, blank=True, validators=[MinValueValidator(0)])
    district = models.CharField(max_length=150, blank=True)
    taken = models.DateField(null=True, blank=True)
    title = models.TextField()
    author = models.TextField()
    license_name = models.CharField(max_length=80)
    license_url = models.URLField()
    source = models.URLField(max_length=2048)
    remote_url = models.URLField(max_length=4096, blank=True)
    digest = models.CharField(max_length=64, unique=True)
    available = models.BooleanField(default=True)
    status = models.CharField(max_length=12, choices=Status, default=Status.PENDING)
    objects = PhotoQuerySet.as_manager()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["provider", "external_id"], name="unique_photo")
        ]
        indexes = [models.Index(fields=["city", "status", "available"])]

    def clean(self):
        if not self.point or not self.city_id:
            return
        if not City.objects.filter(
            pk=self.city_id, center__dwithin=(self.point, D(m=self.city.radius))
        ).exists():
            raise ValidationError("Camera is outside this city's playable area.")
        if (
            self.status == "approved"
            and Photo.objects.filter(
                city=self.city, status="approved", point__dwithin=(self.point, D(m=60))
            )
            .exclude(pk=self.pk)
            .exists()
        ):
            raise ValidationError("An approved photograph is already within 60 metres.")

    def __str__(self):
        return self.title


class ImportRun(models.Model):
    city = models.ForeignKey(City, on_delete=models.PROTECT)
    started = models.DateTimeField(auto_now_add=True)
    finished = models.DateTimeField(null=True)
    added = models.PositiveIntegerField(default=0)
    notes = models.TextField(blank=True)


class Mode(models.TextChoices):
    CLASSIC = "classic"
    DAILY = "daily"
    PRACTICE = "practice"


class Level(models.TextChoices):
    EASY = "easy"
    STANDARD = "standard"
    HARD = "hard"


class Deck(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    area = models.IntegerField(validators=[MinValueValidator(-7)], help_text=AREA_HELP)
    level = models.CharField(choices=Level, default=Level.STANDARD, max_length=10)
    mode = models.CharField(choices=Mode, max_length=10)
    day = models.DateField(null=True)
    photos = models.JSONField(default=list)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["area", "day", "level"], name="one_daily")]


class Game(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    deck = models.ForeignKey(Deck, on_delete=models.PROTECT)
    started = models.DateTimeField(auto_now_add=True)
    score = models.PositiveIntegerField(default=0)
    number = models.PositiveIntegerField(default=1)


class Round(models.Model):
    game = models.ForeignKey(Game, on_delete=models.CASCADE, related_name="rounds")
    number = models.PositiveIntegerField()
    photo = models.ForeignKey(Photo, on_delete=models.PROTECT)
    hint = models.PointField(null=True)
    guess = models.PointField(null=True)
    distance = models.FloatField(null=True)
    score = models.PositiveIntegerField(null=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["game", "number"], name="one_turn")]
