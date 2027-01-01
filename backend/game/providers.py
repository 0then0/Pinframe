"""Providers yield normalized candidates, never active game locations."""

import math
import random
import time
from datetime import UTC, datetime
from urllib.parse import urlencode

from django.conf import settings

from .commons import candidate
from .download import MapillaryError, fetch
from .panoramax import panoramax


def wiki(**params):
    url = "https://commons.wikimedia.org/w/api.php?" + urlencode(
        dict(action="query", format="json", formatversion=2, maxlag=5, **params)
    )
    return fetch(url, {"commons.wikimedia.org"})


def commons(city, limit):
    # GeoSearch returns nearest hits only. Shuffle before loading full metadata.
    try:
        nearby = wiki(
            list="geosearch",
            gscoord=f"{city.center.y}|{city.center.x}",
            gsradius=min(city.radius, 10000),
            gsnamespace=6,
            gslimit=min(limit * 10, 500),
        )
    except (ValueError, OSError):
        if not city.category:
            raise
        nearby = {}
    ids = [
        p["pageid"]
        for p in nearby.get("query", {}).get("geosearch", [])
        if p["title"].lower().endswith((".jpg", ".jpeg"))
    ]
    random.shuffle(ids)
    if city.category and len(ids) < limit:
        cursor: dict[str, str] = {}
        for _ in range(5):
            page = wiki(
                list="categorymembers",
                cmtitle="Category:" + city.category,
                cmtype="file",
                cmlimit=100,
                **cursor,
            )
            ids.extend(p["pageid"] for p in page.get("query", {}).get("categorymembers", []))
            cursor = page.get("continue", {})
            if not cursor or len(ids) >= limit:
                break
            time.sleep(1)
    yield from commons_files(ids[:limit])


def commons360(city, limit):
    radius = min(city.radius, 10000)
    params = dict(
        list="search",
        srnamespace=6,
        srprop="size",
        srsearch=f'nearcoord:{radius}m,{city.center.y},{city.center.x} incategory:"360° panoramas"',
        srlimit=min(500, limit * 10),
    )
    response = wiki(**params)
    if response.get("warnings"):
        raise ValueError("Invalid Commons panorama query")
    ids = [row["pageid"] for row in response["query"]["search"]]
    random.shuffle(ids)
    yield from commons_files(ids[:limit], panorama=True)


def commons_files(ids, *, panorama=False):
    for offset in range(0, len(ids), 50):
        time.sleep(1)
        batch = ids[offset : offset + 50]
        result = wiki(
            pageids="|".join(map(str, batch)),
            prop="imageinfo|revisions",
            rvprop="content",
            rvslots="main",
            iiprop="size|mime|url|extmetadata",
            iiurlwidth=3840 if panorama else 1280,
            iiextmetadatafilter="GPSLatitude|GPSLongitude|LicenseShortName|LicenseUrl|Artist|DateTimeOriginal|Attribution|Restrictions",
        )
        for page in result.get("query", {}).get("pages", []):
            if item := candidate(page, panorama=panorama):
                yield item


def mapillary_boxes(city):
    """Shuffle small search windows over the entire playable disk on each run."""
    x, y = city.center.x, city.center.y
    width = 111320 * math.cos(math.radians(y))
    if abs(y) > 85:
        raise ValueError("Mapillary search requires a Web Mercator latitude")
    # Dense areas can time out above Mapillary's recommended 0.01° windows.
    dx, dy = min(city.radius, 0.01 * width), min(city.radius, 1105.4)
    nx, ny = math.ceil(city.radius / dx), math.ceil(city.radius / dy)
    boxes = []
    for i in range(-nx, nx + 1):
        for j in range(-ny, ny + 1):
            if math.hypot(max(0, abs(i) - 0.5) * dx, max(0, abs(j) - 0.5) * dy) > city.radius:
                continue
            boxes.append(
                (
                    x + (i - 0.5) * dx / width,
                    y + (j - 0.5) * dy / 110540,
                    x + (i + 0.5) * dx / width,
                    y + (j + 0.5) * dy / 110540,
                )
            )
    random.shuffle(boxes)
    return boxes


def mapillary_pages(city, limit, fields, *, panoramas=False):
    if not settings.MAPILLARY_TOKEN:
        raise ValueError("Missing MAPILLARY_TOKEN")
    # Prefer new sectors over following a dense sequence down a single street.
    budget = min(limit, 25)
    queue = [{"bbox": ",".join(map(str, box))} for box in mapillary_boxes(city)[: min(12, budget)]]
    failures = 0
    initial_limit = limit
    for attempt in range(budget):
        if not queue or not limit:
            break
        if attempt:
            time.sleep(1)
        params = queue.pop(0)
        params.update(
            fields=fields, limit=str(min(limit, 50, max(1, math.ceil(limit / (len(queue) + 1)))))
        )
        if panoramas:
            params["is_pano"] = "true"
        try:
            response = fetch(
                "https://graph.mapillary.com/images?" + urlencode(params),
                {"graph.mapillary.com"},
                token=settings.MAPILLARY_TOKEN,
            )
        except OSError:
            failures += 1
            if failures >= 2:
                raise
            continue
        for item in response["data"][:limit]:
            limit -= 1
            yield item
        cursor = response.get("paging", {}).get("cursors", {}).get("after")
        if cursor and cursor != params.get("after"):
            queue.append({**params, "after": cursor})
    if failures:
        raise OSError("Some Mapillary search windows failed")
    if limit == initial_limit:
        raise MapillaryError(
            "Mapillary: no images in sampled windows. If coverage is expected, "
            "check READ and use Client token > View > Access Token, not Client secret."
        )


def mapillary(city, limit, *, panoramas=False):
    fields = "id,geometry,creator,captured_at,is_pano,thumb_1024_url,thumb_original_url"
    for item in mapillary_pages(city, limit, fields, panoramas=panoramas):
        spherical = item.get("is_pano") is True
        url = item.get("thumb_original_url" if spherical else "thumb_1024_url")
        author = (item.get("creator") or {}).get("username")
        if not author or not url or (panoramas and not spherical):
            continue
        lon, lat = item["geometry"]["coordinates"][:2]
        key = str(int(item["id"]))
        yield dict(
            provider="mapillary",
            external_id=key,
            lat=lat,
            lon=lon,
            panorama=spherical,
            remote_url=url,
            source=f"https://www.mapillary.com/app/?pKey={key}",
            author=author,
            license_name="CC BY-SA 4.0",
            license_url="https://creativecommons.org/licenses/by-sa/4.0/",
            taken=datetime.fromtimestamp(item["captured_at"] / 1000, UTC).date(),
            title=f"Mapillary image {key}",
        )


def mapillary360(city, limit):
    return mapillary(city, limit, panoramas=True)


def panoramax_all(city, limit):
    return panoramax(city, limit, require_panorama=False)


PROVIDERS = {
    "panoramax-all": panoramax_all,
    "commons360": commons360,
    "commons": commons,
    "mapillary": mapillary,
    "mapillary360": mapillary360,
    "panoramax": panoramax,
}
