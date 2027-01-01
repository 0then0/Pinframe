"""Read only point tags from Mapillary's z14 MVT index. No JPEG access implied."""

import math
from urllib.parse import urlencode

from django.conf import settings

from .download import fetch

HOST = "tiles.mapillary.com"
WORLD = 1 << 14


def _integer(data, offset):
    value = 0
    for shift in range(0, 70, 7):
        byte = data[offset]
        offset += 1
        value |= (byte & 127) << shift
        if byte < 128:
            return value, offset
    raise ValueError("Invalid varint")


def _fields(data):
    """Scan protobuf fields without materializing geometry or feature tables."""
    pos = 0
    while pos < len(data):
        tag, pos = _integer(data, pos)
        wire = tag & 7
        if wire == 0:
            value, pos = _integer(data, pos)
        else:
            if wire == 2:
                size, pos = _integer(data, pos)
            elif wire in (1, 5):
                size = 8 if wire == 1 else 4
            else:
                raise ValueError("Invalid wire type")
            if pos + size > len(data):
                raise ValueError("Truncated field")
            value = data[pos : pos + size]
            pos += size
        yield tag >> 3, value


def _points(data):
    for tag, layer in _fields(memoryview(data)):
        if tag != 3:
            continue
        keys = []
        boolean_values = set()
        count = 0
        extent = 4096
        name = None
        for field, value in _fields(layer):
            if field == 1:
                name = bytes(value)
                if name != b"image":
                    break
            elif field == 3:
                keys.append(bytes(value))
            elif field == 4:
                # The MVT Value message represents bool_value as field 7.
                if (7, 1) in _fields(value):
                    boolean_values.add(count)
                count += 1
            elif field == 5:
                extent = value
        if name != b"image":
            continue
        pano = keys.index(b"is_pano")
        for field, feature in _fields(layer):
            if field != 2:
                continue
            props = dict(_fields(feature))
            if props.get(3) != 1:
                continue
            geom = props[4]
            if geom[0] != 9:
                continue
            x, pos = _integer(geom, 1)
            y, _ = _integer(geom, pos)
            # Zigzag-encoded negative coordinates and far edges belong to neighbors.
            if x & 1 or y & 1 or x >= 2 * extent or y >= 2 * extent:
                continue
            tags = props[2]
            pos = 0
            spherical = False
            while pos < len(tags):
                key, pos = _integer(tags, pos)
                index, pos = _integer(tags, pos)
                if key == pano:
                    spherical = index in boolean_values
                    break
            yield x / (2 * extent), y / (2 * extent), spherical


def center_tile(lat, lon):
    return int((lon + 180) / 360 * WORLD), int(
        (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * WORLD
    )


def sample_tile(lat, x, y):
    query = urlencode({"access_token": settings.MAPILLARY_TOKEN})
    data = fetch(f"https://{HOST}/maps/vtp/mly1_public/2/14/{x}/{y}?{query}", {HOST}, tile=True)
    scale = 40075016.68 * math.cos(math.radians(lat)) / WORLD / 60
    images = panos = 0
    cells = set()
    pano_cells = set()
    for u, v, spherical in _points(data):
        images += 1
        cell = int(u * scale), int(v * scale)
        cells.add(cell)
        if spherical:
            panos += 1
            pano_cells.add(cell)
    return images, panos, len(cells), len(pano_cells)
