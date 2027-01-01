import json

from django.conf import settings
from django.contrib.gis.geos import Point
from django.core.management.base import BaseCommand, CommandError
from django.db.models import F, Max

from game.catalog import ingest, store
from game.models import City, Photo
from game.places import find_place, places
from game.play import playable_cities
from game.providers import PROVIDERS

DATA = settings.BASE_DIR / "data"


class Command(BaseCommand):
    help = "Load reviewed demo photos or discover new photos for moderation."

    def add_arguments(self, parser):
        target = parser.add_mutually_exclusive_group(required=True)
        target.add_argument(
            "--fill",
            action="store_true",
            help="Top up playable cities in primary key order, counting pending review",
        )
        parser.add_argument(
            "--target", type=int, default=100, help="Desired photos per city for --fill"
        )
        target.add_argument("--demo", action="store_true")
        target.add_argument(
            "--scheduled",
            action="store_true",
            help="Refresh cities enabled for updates in admin, oldest first",
        )
        target.add_argument("--city", help="GeoNames ID or city name from either index")
        target.add_argument("--local", type=int, help="Existing City primary key")
        target.add_argument(
            "--russia", action="store_true", help="Process a bounded batch ordered by population"
        )
        target.add_argument(
            "--world", action="store_true", help="Batch outside Russia in world.csv order"
        )
        parser.add_argument("--offset", type=int, default=0)
        parser.add_argument("--cities", type=int, default=1)
        parser.add_argument("--limit", type=int, default=30)
        parser.add_argument("--provider", choices=PROVIDERS)

    def handle(self, **opts):
        rows = {r["id"]: r for r in places()}

        def register(key):
            row = rows[key]
            return City.objects.get_or_create(
                geoname=int(key),
                defaults=dict(
                    name=row["name"],
                    country=row["country"],
                    center=Point(float(row["longitude"]), float(row["latitude"]), srid=4326),
                    category="Streets in " + row["name"],
                    radius=10000 if int(row["population"]) >= 300000 else 3500,
                ),
            )[0]

        if opts["demo"]:
            count = 0
            for record in json.loads((DATA / "demo.json").read_text()):
                city = register(record.pop("city"))
                image = DATA / "photos" / (record["external_id"] + ".jpg")
                count += store(city, record, demo=image)
            self.stdout.write(f"Loaded {count} reviewed photos")
            return
        if not 1 <= opts["limit"] <= 250 or not 1 <= opts["cities"] <= 25 or opts["offset"] < 0:
            raise CommandError("Use 1–250 candidates, 1–25 cities and a nonnegative offset.")
        providers = [opts["provider"]] if opts["provider"] else settings.PHOTO_PROVIDERS.copy()
        if opts["fill"]:
            if not 5 <= opts["target"] <= 10000:
                raise CommandError("Use a target between 5 and 10000.")
            if not opts["provider"]:
                providers = ["panoramax", "mapillary360", "mapillary", "panoramax-all"]
        if not providers or set(providers) - PROVIDERS.keys():
            raise CommandError("Unknown provider")
        cities: list[City]
        if opts["fill"]:
            start = opts["offset"]
            cities = list(playable_cities().order_by("pk")[start : start + opts["cities"]])
        elif opts["scheduled"]:
            cities = list(
                City.objects.filter(scheduled=True, enabled=True)
                .annotate(last=Max("importrun__started"))
                .order_by(F("last").asc(nulls_first=True), "pk")[: opts["cities"]]
            )
            if not cities:
                self.stdout.write("No scheduled cities")
                return
        elif opts["local"] is not None:
            cities = list(City.objects.filter(pk=opts["local"]))
        elif opts["russia"] or opts["world"]:
            start = opts["offset"]
            keys = [k for k, row in rows.items() if (row["country"] == "RU") == opts["russia"]]
            cities = [register(k) for k in keys[start : start + opts["cities"]]]
        else:
            cities = [register(find_place(rows.values(), opts["city"])["id"])]
        if not cities:
            raise CommandError("No matching cities")
        for city in cities:
            remaining = None
            if opts["fill"]:
                playable = Photo.objects.playable().filter(city=city).count()
                pending = Photo.objects.filter(city=city, status="pending", available=True).count()
                remaining = opts["target"] - playable - pending
                self.stdout.write(f"{city}: {playable} playable, {pending} awaiting review")
                if remaining <= 0:
                    continue
            run = ingest(city, opts["limit"], providers, remaining=remaining)
            self.stdout.write(f"{city}: {run.added} photos added for review. {run.notes}")
