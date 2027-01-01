# Architecture and scoring

Pinframe runs as a single Django application with PostgreSQL and PostGIS. The browser uses React, TypeScript, Leaflet and Tailwind CSS. Vite builds the client for production. See [hosting](hosting.md) for deployment and [contributing](../CONTRIBUTING.md) to work on the code.

## From provider to player

1. A [management command](../backend/game/management/commands/catalog.py) asks [providers](../backend/game/providers.py) for candidate images. Downloads and moderation happen outside the game request path, so games can continue during a provider outage.
2. The [downloader](../backend/game/download.py) restricts HTTPS hosts, checks addresses and image size, projects panoramas into still frames and re-encodes JPEGs without EXIF. The only supported redirect goes from IGN to its public image bucket.
3. The [catalog](../backend/game/catalog.py) uses a provider and external ID to identify an image. A unique file digest prevents duplicate content. The database stores metadata and WGS84 positions, while the media volume stores the processed JPEGs.
4. Only approved, available photos within an enabled city's radius count toward the five-photo minimum. A circular area keeps new cities easy to configure. It approximates the playable area and does not restrict where a player may guess.

## Areas and selection

The [v1 API](http://127.0.0.1:8000/api/v1/docs/) accepts an integer `area` when starting a game. Use a positive city ID from `GET /api/v1/cities/` for a single city. This ID belongs to the local database and differs from the GeoNames ID used for imports.

- The browser starts with World (`-1`). API clients that omit `area` get Russia (`0`).
- Continental values are Europe (`-2`), Asia (`-3`), Africa (`-4`), North America (`-5`), South America (`-6`) and Oceania (`-7`).

The [region mapping](../backend/game/regions.py) uses [GeoNames countryInfo](https://download.geonames.org/export/dump/countryInfo.txt) (© GeoNames, CC BY 4.0). Russian cities between 0° and 60° E, excluding 60° E, count toward Europe. The remaining Russian cities count toward Asia, including the Far East across the antimeridian. Other countries use their GeoNames continent. A city without a region can still appear worldwide and individually.

Classic and Daily shuffle countries before reusing one, then cycle through selected cities as needed. This limits the influence of countries with many cities. Practice draws from all eligible photos and avoids the most recent locations.

## Games and challenges

A deck holds the ordered locations for a game. Daily decks are unique by UTC date, area and difficulty. A challenge link identifies the deck so another player can start an independent game with the same photographs. Keep the game UUID private. Anyone with it can act on the game.

The [API](../backend/game/api.py) locks the game during each action. The initial response includes the city center, credits and a round image URL. It omits the camera position until submission. The source credit and the public catalog may still reveal the answer. Personal statistics are intended for informal play.

## Distance and points

PostGIS calculates geodesic distance in metres. The [scoring function](../backend/game/play.py) awards 5,000 points within 15 m to allow for location uncertainty. Beyond that, the score decreases exponentially.

```text
scale = city radius × difficulty factor
base = round(5000 × exp(−max(0, distance − 15) / scale))
score = max(0, base − hint penalty)
```

The factor is 0.26 for Easy, 0.16 for Standard and 0.08 for Hard. An area hint shows an offset circle with a radius of 16.5% of the city radius, plus a district when available. It subtracts 250 points. Repeated submissions cannot change a completed score.
