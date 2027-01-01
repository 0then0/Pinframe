# <img src="frontend/public/pinframe.svg" width="38" alt=""> Pinframe

[![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue)](LICENSE)
[![Python 3.11 to 3.15](https://img.shields.io/badge/Python-3.11–3.15-3776AB)](backend/pyproject.toml)
[![PostgreSQL 16 to 19 with PostGIS](https://img.shields.io/badge/PostGIS-PostgreSQL%2016–19-336791)](Dockerfile.db)

Pinframe is a free, self-hosted geography game. Study a street photograph, place a pin where you think the camera stood and see how close you came. Play in a familiar city or explore the world. No accounts, ads or subscriptions.

[![A New York round in Pinframe with a street photograph and a guess on the map of Manhattan](docs/round.png)](docs/round.png)

[Mobile result](docs/mobile.png) · [Photo and map credits](backend/data/README.md#interface-and-screenshots) · [City coverage](docs/coverage.md)

The bundled catalog contains **14,675 photographs across 141 cities in 87 countries and territories**, including 5,920 perspective views from 360° panoramas in 116 cities. Each city has at least 100 playable locations. You can zoom and pan within a frame. The game uses still images throughout.

## Quick start

You'll need Docker with Compose v2 or newer, Git, OpenSSL and a POSIX shell. The photos alone take about 2.4 GB. Allow additional space for the checkout, Docker images and a separate copy of the photos in the media volume.

```sh
git clone https://github.com/0then0/Pinframe.git
cd Pinframe
```

From the repository root, generate local secrets, build the services and load the catalog. The first import can take several minutes. The command preserves an existing `.env`.

```sh
test -f .env || sed -e "s/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=$(openssl rand -hex 24)/" \
  -e "s/^DJANGO_SECRET_KEY=.*/DJANGO_SECRET_KEY=$(openssl rand -hex 32)/" .env.example > .env
docker compose build
docker compose run --rm web python manage.py migrate
docker compose run --rm web python manage.py catalog --demo
docker compose up -d --wait
```

Open **[Pinframe](http://127.0.0.1:8000/)**. No photo provider token is needed. The map loads tiles over the internet. Use `docker compose down` to stop the services and `docker compose up -d --wait` to start them again. Keep the database and media volumes.

## How to play

1. Choose **World**, pick a continent under **Region**, or search for a city by name or country.
2. Select a mode and difficulty. **Classic** has five distinct locations. **Daily** gives everyone on the same server the same five locations for that area and difficulty until midnight UTC. **Practice** continues indefinitely and repeats locations after a full cycle.
3. Zoom in on the photograph and drag to explore it. Click or tap the map to place your pin. Move it as often as you like before choosing **Confirm guess**.
4. The gold marker shows the camera position. Earn up to 5,000 points per round. Harder levels reward tighter guesses. **Area hint** costs up to 250 points.
5. After five Classic or Daily rounds, copy your result or share a challenge link. Your friend plays the same locations with a separate score.

**Keyboard controls.** Focus the photo and use +/− to zoom or the arrow keys to pan. Focus the map, move it with the arrow keys and press Enter to pin the center.

The interface supports English, Russian, Spanish, German, French, Japanese and Brazilian Portuguese. Language, theme and personal statistics stay in your browser. Refreshing the page leaves the current game. Photo credits can reveal the location, and contributor-supplied coordinates can be imprecise.

## Project guides

- [Self-hosting](docs/hosting.md) covers configuration, HTTPS, map tiles, upgrades and troubleshooting.
- [Managing photos](docs/catalog.md) explains how to add cities, configure providers and moderate imports.
- [Contributing](CONTRIBUTING.md) covers development, tests and pull requests.
- [Architecture and scoring](docs/decisions.md) explains how the Django REST API, PostGIS and the React client work together.

A running instance provides [Swagger UI](http://127.0.0.1:8000/api/v1/docs/), the [OpenAPI schema](http://127.0.0.1:8000/api/v1/schema/) and a [health check](http://127.0.0.1:8000/health/).

## License and community

The code is licensed under the [Apache License 2.0](LICENSE). Photographs, geographic data, maps, fonts and third-party software have [separate licenses and attribution requirements](backend/data/README.md).

[Changelog](CHANGELOG.md) · [Code of Conduct](CODE_OF_CONDUCT.md) · [Security and image removal](SECURITY.md)
