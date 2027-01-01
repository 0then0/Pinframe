"""Whitelist camera-tagged, attributable Commons photographs."""

import html
import re
from datetime import date
from urllib.parse import urlsplit


def plain(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", str(value))).split())


def candidate(page, *, panorama=False):
    if not page.get("imageinfo") or not page.get("revisions"):
        return None
    text = page["revisions"][0]["slots"]["main"].get("content", "")
    # Primary search results may describe the subject rather than the camera.
    if not re.search(r"\{\{\s*location(?:[ _]dec)?\s*\|", text, re.I) or re.search(
        r"\{\{\s*object[ _]location", text, re.I
    ):
        return None
    image = page["imageinfo"][0]
    spherical = re.search(r"\{\{\s*pano360\s*[|}]", text, re.I)
    if bool(spherical) != panorama:
        return None
    if panorama and (image["width"] != 2 * image["height"] or image["width"] < 3840):
        return None
    if (
        image["mime"] != "image/jpeg"
        or min(image["width"], image["height"]) < 600
        or max(image["width"], image["height"]) < 1000
    ):
        return None
    meta = {k: plain(v["value"]) for k, v in image["extmetadata"].items()}
    license_url = meta.get("LicenseUrl", "").replace("http://", "https://")
    author = meta.get("Attribution") or meta.get("Artist", "")
    if (
        not re.fullmatch(
            r"https://creativecommons.org/licenses/by(-sa)?/(2\.0|2\.5|3\.0|4\.0)/?", license_url
        )
        or not author
        or len(author) > 400
        or meta.get("Restrictions")
    ):
        return None
    try:
        lat, lon = float(meta["GPSLatitude"]), float(meta["GPSLongitude"])
    except (KeyError, ValueError):
        return None
    stamp = re.search(r"\{\{taken[ _]on\s*\|\s*(\d{4}-\d{2}-\d{2})", text, re.I)
    taken: str | None
    try:
        taken = date.fromisoformat(
            stamp[1] if stamp else meta.get("DateTimeOriginal", "")[:10]
        ).isoformat()
    except ValueError:
        taken = None
    url = image.get("thumburl") or image["url"]
    return dict(
        provider="commons",
        panorama=panorama,
        external_id=str(page["pageid"]),
        lat=lat,
        lon=lon,
        author=author,
        license_name=meta["LicenseShortName"],
        license_url=license_url,
        source=f"https://commons.wikimedia.org/?curid={page['pageid']}",
        remote_url=urlsplit(url)._replace(query="").geturl(),
        taken=taken,
        title=page["title"].removeprefix("File:"),
    )
