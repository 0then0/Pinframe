"""Bounded provider survey. Count observations, never persist API responses or tokens."""

import csv
import math
import time
from urllib.parse import urlencode

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from game.download import RateLimited, fetch
from game.mapillary_tiles import center_tile, sample_tile
from game.panoramax import INDEX
from game.places import find_place, places


def observations(city, panoramas, limit):
    y, x = float(city["latitude"]), float(city["longitude"])
    dy = 10000 / 110000
    dx = dy / math.cos(math.radians(y))
    params = {"bbox": f"{x - dx},{y - dy},{x + dx},{y + dy}", "limit": limit}
    if panoramas:
        params["filter"] = "field_of_view = 360"
    data = fetch(f"https://{INDEX}/api/search?" + urlencode(params), {INDEX})
    for item in data["features"]:
        lon, lat = item["geometry"]["coordinates"][:2]
        yield (
            item["id"],
            lon,
            lat,
            item["properties"].get("pers:interior_orientation", {}).get("field_of_view") == 360,
        )


def measure(city, rows):
    lat, lon = float(city["latitude"]), float(city["longitude"])
    seen = set()
    count = pano = 0
    cells: dict[tuple[int, int], list[tuple[float, float]]] = {}
    for key, x, y, is_pano in rows:
        east = math.radians(x - lon) * 6371000 * math.cos(math.radians(lat))
        north = math.radians(y - lat) * 6371000
        if key in seen or math.hypot(east, north) > 10000:
            continue
        seen.add(key)
        count += 1
        pano += int(is_pano)
        i, j = math.floor(east / 60), math.floor(north / 60)
        if all(
            math.hypot(east - a, north - b) > 60
            for m in range(i - 1, i + 2)
            for n in range(j - 1, j + 2)
            for a, b in cells.get((m, n), [])
        ):
            cells.setdefault((i, j), []).append((east, north))
    return count, pano, sum(len(group) for group in cells.values())


class Command(BaseCommand):
    help = "Sample Panoramax within 10 km or Mapillary z14 tiles, writing CSV to stdout."

    def add_arguments(self, parser):
        parser.add_argument("--cities", type=int, default=10)
        parser.add_argument("--offset", type=int, default=0)
        parser.add_argument("--limit", type=int, default=200)
        parser.add_argument("--city")
        parser.add_argument("--world", action="store_true", help="Batch outside Russia")
        parser.add_argument("--provider", choices=["panoramax", "mapillary"], default="panoramax")
        parser.add_argument("--ring", type=int, choices=[0, 1], default=0)

    def tiles(self, writer, cities, ring):
        if not settings.MAPILLARY_TOKEN:
            raise CommandError("Missing MAPILLARY_TOKEN")
        if len(cities) * (2 * ring + 1) ** 2 > 36:
            raise CommandError("At most 36 tiles per run")
        writer.writerow(
            [
                "geoname",
                "city",
                "z14_x",
                "z14_y",
                "images",
                "panoramas",
                "occupied_60m_cells",
                "pano_cells",
                "status",
            ]
        )
        for city in cities:
            lat = float(city["latitude"])
            x, y = center_tile(lat, float(city["longitude"]))
            for i in range(x - ring, x + ring + 1):
                for j in range(y - ring, y + ring + 1):
                    prefix = [city["id"], city["name"], i, j]
                    try:
                        writer.writerow([*prefix, *sample_tile(lat, i, j), "sample"])
                    except RateLimited as e:
                        raise CommandError("Rate limited. Resume later.") from e
                    except (ValueError, OSError, IndexError, KeyError, TypeError):
                        writer.writerow([*prefix, "", "", "", "", "error"])
                    self.stdout.flush()
                    time.sleep(1)

    def handle(self, **opts):
        limit = opts["limit"]
        if not 1 <= limit <= 500 or not 1 <= opts["cities"] <= 150 or opts["offset"] < 0:
            raise CommandError("Invalid range")
        if opts["city"]:
            cities = [find_place(places(), opts["city"])]
        else:
            cities = [c for c in places() if (c["country"] != "RU") == opts["world"]]
        start = opts["offset"]
        writer = csv.writer(self.stdout, lineterminator="\n")
        if opts["provider"] == "mapillary":
            return self.tiles(writer, cities[start : start + opts["cities"]], opts["ring"])
        writer.writerow(
            ["geoname", "city", "provider", "images", "panoramas", "locations_60m", "status"]
        )
        for city in cities[start : start + opts["cities"]]:
            prefix = [city["id"], city["name"], opts["provider"]]
            try:
                rows = list(observations(city, False, limit))
                capped = len(rows) >= limit
                if capped:
                    time.sleep(1)
                    rows.extend(observations(city, True, limit))
                writer.writerow([*prefix, *measure(city, rows), "capped" if capped else "sample"])
            except RateLimited as e:
                raise CommandError("Rate limited. Resume later.") from e
            except (OSError, ValueError, TypeError, KeyError, IndexError):
                writer.writerow([*prefix, "", "", "", "error"])
            self.stdout.flush()
            time.sleep(1)
