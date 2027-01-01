"""Public panoramas from the federated Panoramax STAC index."""

import math
import time
from datetime import datetime
from urllib.parse import parse_qs, urlencode, urlsplit
from uuid import UUID

from .download import IGN, OSM_FR, fetch

INDEX = "api.panoramax.xyz"


def candidate(item, *, require_panorama=True):
    props = item["properties"]
    camera = props["pers:interior_orientation"]
    spherical = camera.get("field_of_view") == 360
    key = str(UUID(item["id"]))
    collection = str(UUID(item["collection"]))
    if props["license"] == "etalab-2.0":
        host = IGN
        url = f"https://{host}/api/pictures/{key}/hd.jpg"
        license_name = "Licence Ouverte 2.0"
        license_url = "https://www.data.gouv.fr/pages/legal/licences/etalab-2-0"
    elif props["license"] == "CC-BY-SA-4.0":
        host = OSM_FR
        folder = "/".join(key[i : i + 2] for i in range(0, 8, 2))
        url = f"https://{host}/images/{folder}/{key[9:]}.jpg"
        license_name = "CC BY-SA 4.0"
        license_url = "https://creativecommons.org/licenses/by-sa/4.0/"
    else:
        return None
    if (
        props.get("geovisio:visibility") != "anyone"
        or props.get("geovisio:status") != "ready"
        or not props.get("geovisio:producer")
        or (require_panorama and not spherical)
        or camera.get("visible_area")
        or item["geometry"]["type"] != "Point"
        or item["assets"]["hd"]["href"] != url
    ):
        return None
    lon, lat = item["geometry"]["coordinates"][:2]
    updated = datetime.fromisoformat(props["updated"]).date()
    return dict(
        provider="panoramax",
        panorama=spherical,
        external_id=key,
        lat=lat,
        lon=lon,
        accuracy=props.get("quality:horizontal_accuracy"),
        remote_url=url,
        source=f"https://{host}/#focus=pic&pic={key}&seq={collection}",
        author=props["geovisio:producer"],
        license_name=license_name,
        license_url=license_url,
        taken=datetime.fromisoformat(props["datetime"]).date().isoformat(),
        title=f"{props.get('original_file:name') or key} · {host} · {updated}",
    )


def panoramax(city, limit, *, require_panorama=True):
    x, y = city.center.x, city.center.y
    dy = city.radius / 110000
    dx = dy / math.cos(math.radians(y))
    params = {"bbox": f"{x - dx},{y - dy},{x + dx},{y + dy}"}
    if require_panorama:
        params["filter"] = "field_of_view = 360"
    while limit > 0:
        url = f"https://{INDEX}/api/search?" + urlencode({**params, "limit": min(250, limit)})
        page = fetch(url, {INDEX})
        if not page["features"]:
            break
        for item in page["features"][:limit]:
            limit -= 1
            try:
                record = candidate(item, require_panorama=require_panorama)
            except (ValueError, KeyError, TypeError, IndexError, AttributeError):
                continue
            if record:
                yield record
        link = next((v["href"] for v in page["links"] if v["rel"] == "next"), "")
        cursor = parse_qs(urlsplit(link).query).get("page")
        if not cursor or not limit:
            break
        params["page"] = cursor[0]
        time.sleep(1)
