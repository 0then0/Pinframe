import pytest
from django.contrib.gis.geos import Point
from django.core.cache import cache
from rest_framework.test import APIClient

from game.models import City, Photo


@pytest.fixture(autouse=True)
def isolate(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    cache.clear()


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def city(db):
    c = City.objects.create(name="Test City", center=Point(39.2, 51.67, srid=4326))
    for n in range(5):
        Photo.objects.create(
            city=c,
            point=Point(39.2 + n * 0.005, 51.68, srid=4326),
            status="approved",
            digest=f"{n:064x}",
            provider="commons",
            external_id=str(n),
            author="Test",
            title="Secret street",
            source=f"https://commons.wikimedia.org/?curid={n}",
            license_name="CC BY 4.0",
            license_url="https://creativecommons.org/licenses/by/4.0/",
        )
    return c
