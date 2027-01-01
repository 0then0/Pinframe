# Contributing to Pinframe

For a bug, include steps to reproduce it, the expected result and the browser or Docker version. Discuss new providers, dependencies and API changes in an issue before implementation. Use [private reporting](SECURITY.md) for vulnerabilities or sensitive photographs.

## Development

Complete the [quick start](README.md#quick-start) first. Use Node.js 24 and npm for the client. The development image includes Python, uv and the backend tools. Run the following from the repository root.

```sh
docker compose -f compose.yaml -f compose.dev.yaml up -d --build --wait
cd frontend
npm ci
npm run dev
```

Open [Vite](http://localhost:5173/). It proxies API calls to port 8000. The override mounts `backend/` into the container and enables Django development settings. Use [Admin](http://127.0.0.1:8000/admin/) on the Django port. Keep development services private. To switch back to the packaged app, run `docker compose up -d --build --wait` from the root.

### Where to make changes

- [backend/game](backend/game/) contains the Django models, REST API, scoring, image providers and management commands. [backend/config](backend/config/) contains settings and routes. The uv lockfile selects Django 5.2 on Python 3.11–3.14 and Django 6.1 on Python 3.15.
- [frontend/src](frontend/src/) contains the React interface, Leaflet map, photo viewer and translations. Update all seven [locales](frontend/src/locales/) when adding interface text.
- [backend/tests](backend/tests/) uses pytest and pytest-django. Client unit tests use Vitest. [Browser tests](frontend/e2e/) use Playwright on desktop and mobile.

See [architecture and scoring](docs/decisions.md) for the request flow and [catalog management](docs/catalog.md) for adding locations.

## Checks

With the development services and Vite running, open a second terminal at the repository root. Backend tests create a disposable PostGIS database. The catalog test imports the bundled photos and needs additional disk space.

```sh
docker compose exec web sh -ec 'uv lock --check --offline && ruff check . && ruff format --check . && mypy game config && pytest'
docker compose exec web python manage.py makemigrations --check --dry-run
docker compose exec web python manage.py spectacular --validate --fail-on-warn --file /dev/null
```

The client uses Biome for linting and formatting. Run `npm run format` to apply formatting. The production build includes strict TypeScript checking.

```sh
cd frontend
npm run check && npm test && npm run build
npx playwright install chromium
BASE_URL=http://localhost:5173 npm run e2e
```

For the packaged application, run `npm run e2e` with its default URL of `http://127.0.0.1:8000`. Browser tests create anonymous game records on the target server. Use a local test instance with the bundled catalog. The tests intercept default OpenStreetMap tile requests.

## Pull requests

Keep changes focused. Use English for project text and [Conventional Commits](https://www.conventionalcommits.org/) for commit messages. Include regression tests for behavior changes. Stub provider requests and avoid live public tile traffic in CI. Include Django migrations and changes to the uv or npm lockfile where applicable. Update [Unreleased](CHANGELOG.md#unreleased) for visible changes and report which checks you ran.

## Reviewing photos

1. Confirm the original source, creator and exact license. Preserve the title, required attribution and any change notice. Only include files that permit redistribution and the processing used here.
2. Check that the coordinates mark the camera position. Compare the visible scene with the map. Reject object-only, inaccurate or conflicting coordinates.
3. Look for useful, public, recognizable surroundings. Reject close-ups, sensitive locations, interiors, identifying faces, visible private details, near-duplicates and unusable framing. Check both wide and narrow crops.
4. Verify the city radius, sampling distance and availability. Keep new imports pending until reviewed. Use **Remove from play** to withdraw a photo from play.
5. For a bundled photo contribution, include a sanitized JPEG under `backend/data/photos/` named by external image ID and a matching [manifest](backend/data/demo.json) entry. Run `docker compose exec web pytest tests/test_catalog.py::test_demo_is_replayable_and_attributed` and update [city coverage](docs/coverage.md). Do not include an original camera file or access token.

Code contributions are under the [Apache License 2.0](LICENSE). Media and data retain their individual licenses. Follow the [Code of Conduct](CODE_OF_CONDUCT.md) and [security reporting procedure](SECURITY.md).
