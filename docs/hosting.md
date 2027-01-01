# Hosting Pinframe

Start with the [local setup](../README.md#quick-start). Run all commands from the repository root. The [Compose stack](../compose.yaml) runs a private PostgreSQL database with PostGIS and a web service bound to `127.0.0.1:8000`. Gunicorn runs Django, and WhiteNoise serves the compiled client and static assets. Django serves round images from the media volume.

## Configuration

Use [.env.example](../.env.example) as the reference for your local `.env`. Keep secrets out of version control. After changing runtime settings, recreate the web service.

```sh
docker compose up -d --no-deps --force-recreate --wait web
```

- **Application.** Keep `DJANGO_ENV=production` for hosting. Set `DJANGO_SECRET_KEY` to an independent random value of at least 50 characters. `PORT` changes the host port. Use comma-separated hostnames without spaces in `ALLOWED_HOSTS`. Include `127.0.0.1` for the health check.
- **Database.** `POSTGRES_PASSWORD` initializes a new database. Editing the environment file alone cannot rotate the password of an existing database user.
- **Build versions.** `PYTHON_VERSION` defaults to 3.13 and supports 3.11 through 3.15. `POSTGRES_VERSION` defaults to 17 and supports 16 through 19. Rebuild images for version changes. Never switch PostgreSQL major versions on an existing data volume. Use a fresh volume and tested backup and restore, or follow the [PostgreSQL upgrade procedure](https://www.postgresql.org/docs/current/upgrading.html).
- **Photo imports.** Configure `CONTACT_URL`, `PHOTO_PROVIDERS` and optional `MAPILLARY_TOKEN` using the [catalog guide](catalog.md). The bundled photos work without live imports.

## Public access

Place a trusted HTTPS reverse proxy in front of the loopback port. Preserve the Host header, overwrite X-Forwarded-Proto and X-Forwarded-For, and prevent direct access to Gunicorn. With one trusted proxy configured this way, set `TRUST_PROXY=1`. This enables HTTPS redirection except for the health check. Restrict access to Django Admin and apply rate limits at the proxy.

Set `HSTS_SECONDS` only after verifying HTTPS. Leave `HSTS_INCLUDE_SUBDOMAINS` and `HSTS_PRELOAD` disabled unless all affected hosts are ready. Run `docker compose exec web python manage.py check --deploy` and review the findings before opening the site to players.

### Map tiles

Browsers fetch map tiles directly. Set `TILE_URL` to a Leaflet URL template with `{z}`, `{x}` and `{y}`. Set `TILE_CREDIT` and `TILE_CREDIT_URL` to the required attribution. Keep OpenStreetMap attribution where applicable.

The default [OpenStreetMap tile service](https://operations.osmfoundation.org/policies/tiles/) has limited capacity and no availability guarantee. Keep attribution visible, allow normal caching and send a valid browser referrer. Avoid bulk downloads and offline prefetching. Choose an appropriate provider or host tiles for sustained traffic.

## Upgrades and backups

Back up the **database** and **media** volumes together and store a secure copy of the configuration. The database holds game history, photo metadata and moderation decisions. The media volume holds processed images. Restoring the bundled catalog alone cannot recover local imports or decisions. Plan how long to retain anonymous games and guesses.

After updating the checkout, review the [changelog](../CHANGELOG.md) and run the following during a maintenance window.

```sh
docker compose build
docker compose run --rm web python manage.py migrate
docker compose run --rm web python manage.py catalog --demo
docker compose up -d --wait
```

Skip the catalog command if you maintain a private catalog without the bundled photos. Repeating it adds missing eligible records and respects previous moderation decisions. Avoid `docker compose down -v` unless you intend to delete the volumes.

## Troubleshooting

- **Service unavailable.** Run `docker compose ps` and `docker compose logs --tail=80 web db`. Check [health](http://127.0.0.1:8000/health/) and confirm the configured port and allowed hosts.
- **Empty city list.** Check [the cities endpoint](http://127.0.0.1:8000/api/v1/cities/). Run the catalog command above or approve at least five available locations inside an enabled city.
- **Map missing or showing a 403 message.** Inspect tile requests in the browser. Check the URL, provider policy, referrer and quota. If access is blocked, resolve the policy issue or configure another authorized service.
- **Admin login fails over HTTP.** Production uses secure cookies. Use HTTPS or the [local development configuration](../CONTRIBUTING.md#development).
