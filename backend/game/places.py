"""GeoNames lookup shared by catalog imports and provider surveys."""

import csv

from django.conf import settings
from django.core.management.base import CommandError


def places():
    for filename in ("russia.csv", "world.csv"):
        with (settings.BASE_DIR / "data" / filename).open(encoding="utf-8") as file:
            for row in csv.DictReader(file):
                row.setdefault("country", "RU")
                yield row


def find_place(rows, query):
    matches = [
        row for row in rows if row["id"] == query or row["name"].casefold() == query.casefold()
    ]
    if len(matches) != 1:
        raise CommandError("Use a unique GeoNames ID from data/russia.csv or data/world.csv")
    return matches[0]
