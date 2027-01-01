"""Bounded provider requests. Reject untrusted redirects and never resolve a checked name twice."""

import ipaddress
import json
import math
import re
import socket
import ssl
import time
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from http.client import HTTPException, HTTPSConnection
from io import BytesIO
from urllib.parse import urlsplit

from django.conf import settings
from PIL import Image, ImageOps

OSM_FR = "panoramax.openstreetmap.fr"
IGN = "panoramax.ign.fr"
STORAGE = "panoramax-storage-public-fast.s3.gra.perf.cloud.ovh.net"
IMAGE_HOSTS = {
    "panoramax": {IGN, OSM_FR},
    "commons": {"upload.wikimedia.org", "thumb.wikimedia.org"},
    "mapillary": {"scontent.xx.fbcdn.net"},
}
MAX_SIZE = 12 * 1024 * 1024


class MapillaryError(ValueError):
    """Safe diagnostic without response text or credentials."""


def graph_error(status, data):
    try:
        payload = json.loads(data)
    except ValueError:
        payload = {}
    detail = f"Mapillary HTTP {status}"
    match payload:
        case {"error": {"code": 100, "error_subcode": 33}}:
            detail += " (100/33): object unavailable or access denied. Check Client token, not Client secret."
        case {"error": {"code": 190}}:
            detail += " (190): check MAPILLARY_TOKEN."
    return MapillaryError(detail)


class RateLimited(Exception):
    """Stop requests to this provider for the current import."""


class PublicConnection(HTTPSConnection):
    def connect(self):
        for info in socket.getaddrinfo(self.host, 443, type=socket.SOCK_STREAM):
            address = str(info[4][0])
            ip = ipaddress.ip_address(address)
            if not ip.is_global or ip.is_multicast:
                raise ValueError("Non-public address")
            try:
                raw = socket.create_connection((address, 443), timeout=8)
            except OSError:
                continue
            self.sock = ssl.create_default_context().wrap_socket(raw, server_hostname=self.host)
            return
        raise OSError("Unreachable provider")


def fetch(url, hosts, *, token=None, photo=False, tile=False):
    maximum = 42000000 if tile else MAX_SIZE
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or not (
            parsed.netloc in hosts
            or (
                photo
                and "scontent.xx.fbcdn.net" in hosts
                and re.fullmatch(r"scontent-[a-z]{3}\d+-\d+\.xx\.fbcdn\.net", parsed.netloc)
            )
        )
        or not parsed.path.startswith("/")
        or parsed.fragment
    ):
        raise ValueError("Invalid provider URL")
    headers = {"User-Agent": f"Pinframe/0.1 ({settings.CONTACT_URL})"}
    if token:
        headers["Authorization"] = "OAuth " + token
    for attempt in range(3):
        conn = PublicConnection(parsed.netloc, timeout=35 if tile else 10)
        delay = 2**attempt
        rate_limited = False
        try:
            conn.request(
                "GET", parsed.path + ("?" + parsed.query if parsed.query else ""), headers=headers
            )
            response = conn.getresponse()
            if photo and response.status == 302 and parsed.netloc == IGN:
                # The IGN API serves one hop to its public image bucket only.
                return fetch(response.getheader("Location", ""), {STORAGE}, photo=True)
            if response.status == 200:
                if photo and response.headers.get_content_type() != "image/jpeg":
                    raise ValueError("Expected JPEG")
                if int(response.headers.get("Content-Length", 0)) > maximum:
                    raise ValueError("Response too large")
                data = response.read(maximum + 1)
                if len(data) > maximum:
                    raise ValueError("Response too large")
                if photo or tile:
                    return data
                result = json.loads(data)
                if "error" not in result:
                    return result
                if result["error"].get("code") not in (
                    "maxlag",
                    "ratelimited",
                    "cirrussearch-too-busy-error",
                ):
                    raise ValueError("Provider API error")
            elif parsed.netloc == "graph.mapillary.com" and response.status in (400, 401, 403):
                raise graph_error(response.status, response.read(8192))
            elif response.status not in (429, 500, 502, 503, 504):
                raise ValueError(f"Provider returned HTTP {response.status}")
            rate_limited = response.status == 429 or (
                response.status == 200 and result["error"].get("code") == "ratelimited"
            )
            retry = response.headers.get("Retry-After")
            if retry:
                delay = max(
                    delay,
                    int(retry)
                    if retry.isdigit()
                    else int((parsedate_to_datetime(retry) - datetime.now(UTC)).total_seconds())
                    + 1,
                )
        except (OSError, HTTPException):
            pass
        finally:
            conn.close()
        if delay > 60 or attempt == 2:
            if rate_limited or delay > 60:
                raise RateLimited
            raise OSError("Provider unavailable")
        time.sleep(delay)


def frame(image: Image.Image, yaw: float = 0) -> Image.Image:
    """Project a 90° rectilinear view. Yaw is measured in radians."""
    if image.width != 2 * image.height:
        raise ValueError("Expected an equirectangular panorama")
    width, height = 1280, 960
    scale = image.width / (2 * math.pi)

    def project(x, y):
        u, v = (2 * x - width) / width, (2 * y - height) / width
        return (
            image.width / 2 + scale * (yaw + math.atan(u)),
            image.height / 2 + scale * math.atan2(v, math.hypot(1, u)),
        )

    mesh = []
    step = 16
    for x in range(0, width, step):
        for y in range(0, height, step):
            right, bottom = x + step, y + step
            corners = (
                *project(x, y),
                *project(x, bottom),
                *project(right, bottom),
                *project(right, y),
            )
            mesh.append(((x, y, right, bottom), corners))
    return image.transform((width, height), Image.Transform.MESH, mesh, Image.Resampling.BICUBIC)


def sanitize(data: bytes, *, panorama: bool = False, yaw: float = 0) -> bytes:
    if len(data) > MAX_SIZE:
        raise ValueError("Image too large")
    with Image.open(BytesIO(data), formats=["JPEG"]) as image:
        if panorama:
            if image.width != image.height * 2 or not 3840 <= image.width <= 10000:
                raise ValueError("Unsupported panorama dimensions")
            # Downsample in the JPEG decoder before allocating a full-size raster.
            if image.width * image.height > 16000000:
                image.draft("RGB", (image.width // 2, image.height // 2))
        if (
            image.width * image.height > 16000000
            or min(image.size) < 500
            or max(image.size) < 960
            or max(image.size) > 3 * min(image.size)
        ):
            raise ValueError("Unsuitable dimensions")
        image.load()
        clean = ImageOps.exif_transpose(image).convert("RGB")
        if panorama:
            clean = frame(clean, yaw)
        clean.thumbnail((1600, 1600))
        out = BytesIO()
        clean.info.clear()
        clean.save(out, "JPEG", quality=88, optimize=True)
        return out.getvalue()
