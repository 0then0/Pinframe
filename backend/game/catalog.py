import hashlib
import logging
import math
import time

from django.conf import settings
from django.contrib.gis.geos import Point
from django.contrib.gis.measure import D
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from PIL import Image

from .download import IMAGE_HOSTS, MapillaryError, RateLimited, fetch, sanitize
from .models import City, ImportRun, Photo
from .providers import PROVIDERS

logger = logging.getLogger(__name__)


def store(city, record, *, demo=None):
    fields = record.copy()
    lat, lon = fields.pop("lat"), fields.pop("lon")
    if not (-90 <= lat <= 90 and -180 <= lon <= 180 and math.isfinite(lat + lon)):
        raise ValueError("Invalid coordinates")
    point = Point(lon, lat, srid=4326)
    if not City.objects.filter(pk=city.pk, center__dwithin=(point, D(m=city.radius))).exists():
        return False
    previous = Photo.objects.filter(
        provider=fields["provider"], external_id=fields["external_id"]
    ).first()
    if previous and (previous.available or previous.status in ["removed", "rejected"]):
        return False
    if (
        not previous
        and Photo.objects.filter(
            city=city, point__dwithin=(point, D(m=60)), status__in=["pending", "approved"]
        ).exists()
    ):
        return False
    if demo:
        image = demo.read_bytes()
    else:
        provider = fields["provider"]
        url = fields["remote_url"]
        time.sleep(1)
        image = sanitize(
            fetch(url, IMAGE_HOSTS[provider], photo=True), panorama=fields.get("panorama", False)
        )
        if provider == "mapillary":
            fields["remote_url"] = ""  # signed CDN URLs expire
    digest = hashlib.sha256(image).hexdigest()
    if previous and digest != previous.digest:
        return False
    obj = previous or Photo(
        **fields, city=city, point=point, digest=digest, status="approved" if demo else "pending"
    )
    obj.available = True
    with transaction.atomic():
        City.objects.select_for_update().get(pk=city.pk)
        obj.full_clean()
        path = settings.MEDIA_ROOT / (digest + ".jpg")
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(image)
        obj.save()
    return True


def provider_service(name):
    return name.removesuffix("360").removesuffix("-all")


def ingest(city, limit, providers, *, remaining=None):
    run = ImportRun.objects.create(city=city)
    notes = []
    errors = (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        OverflowError,
        AttributeError,
        ValidationError,
        IntegrityError,
        Image.DecompressionBombError,
    )
    try:
        for name in providers.copy():
            if name not in providers:
                continue
            if provider_service(name) == "mapillary" and not settings.MAPILLARY_TOKEN:
                notes.append("mapillary: no token")
                continue
            try:
                for record in PROVIDERS[name](city, limit):
                    try:
                        if store(city, record):
                            run.added += 1
                            if remaining is not None and run.added >= remaining:
                                return run
                    except errors as exc:
                        notes.append(f"{name} image skipped ({type(exc).__name__})")
            except MapillaryError as exc:
                notes.append(str(exc))
            except RateLimited:
                notes.append(f"{name} rate limited")
                # General and panorama searches share the same service quota.
                providers[:] = [
                    p for p in providers if provider_service(p) != provider_service(name)
                ]
            except errors as exc:
                notes.append(f"{name} unavailable ({type(exc).__name__})")
            if run.added and remaining is None:
                break
    finally:
        run.notes = "\n".join(notes)
        run.finished = timezone.now()
        run.save()
        logger.info(
            "Import %s for city %s added %s, notices %s", run.pk, city.pk, run.added, len(notes)
        )
    return run
