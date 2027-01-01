# Managing the photo catalog

The [quick start](../README.md#quick-start) loads reviewed photographs from this repository. Use this guide to add a city or refresh an existing one. Live imports require internet access and place new photos in **Pending** for review. They do not update the repository files.

## Before importing

1. Set `CONTACT_URL` in your local `.env` to a public contact for your instance. Check [provider licenses and attribution](../backend/data/README.md).
2. Choose providers below and [recreate the web service](hosting.md#configuration) after editing the environment.
3. Run `docker compose exec web python manage.py createsuperuser`. Sign in to [Django Admin](http://127.0.0.1:8000/admin/) using the local development setup, or use your site's HTTPS admin URL.

### Providers

- `commons` searches Wikimedia Commons for camera-tagged photographs. `commons360` selects eligible spherical images. Neither requires a token.
- `panoramax` searches for 360° images. `panoramax-all` also accepts ordinary photos. The importer supports eligible IGN and OSM France sources without a token.
- `mapillary` searches for street images. `mapillary360` restricts the search to panoramas. In the [developer dashboard](https://www.mapillary.com/dashboard/developers), enable READ and copy **Client token → View → Access Token** into `MAPILLARY_TOKEN`. Keep it server-side. Using the Client secret can produce empty searches or [error 100/33](https://forum.mapillary.com/t/new-app-graph-api-returns-no-images-error-subcode-33/10767/9) even when metadata tiles load.

For ordinary imports, `PHOTO_PROVIDERS=commons,mapillary` tries Commons first. The importer stops after the first provider that adds a photo. It skips Mapillary without a token. Set `--provider` to use one source exclusively. The `--fill` command has its own order.

## Add a city

Run commands from the repository root with the web service running. The following example searches for New York panorama frames. Substitute another name or a GeoNames ID from the [Russian](../backend/data/russia.csv) or [international](../backend/data/world.csv) index. Use an ID for ambiguous names.

```sh
docker compose exec web python manage.py catalog --city "New York City" --provider commons360 --limit 20
```

A search can return zero eligible photos. Check **Import runs** in Admin, try another provider or use the [coverage survey](coverage.md#repeat-the-survey) before a larger import. To use an area outside the indexes, create a city in Admin, set its country, center and radius in metres, then use `--local` with its database ID instead of `--city`.

## Review and publish

Check the city center and radius. Indexed cities default to 10 km at populations of 300,000 or more and 3.5 km below that threshold. The circle can cross municipal boundaries.

Open **Photos**, filter by **Pending**, and inspect the preview, camera position, source and license using the [review checklist](../CONTRIBUTING.md#reviewing-photos). Select **Approve reviewed photographs** or **Reject photographs**. A city appears in the game once it is enabled and has five available, approved locations inside its radius. Approved points in the same city must be more than 60 m apart.

Use **Remove from play** to withdraw a published image. The record and file remain stored. Existing challenges that depend on the image may become unavailable. See [image removal](../SECURITY.md) for additional steps.

## Batch updates

Run one importer at a time. Each live catalog command accepts 1–25 cities and a candidate limit of 1–250 per provider per city. Defaults are one city and 30 candidates. A limit controls the search effort, not the number of approved photos.

```sh
docker compose exec web python manage.py catalog --fill --target 100 --cities 5 --offset 0 --limit 250
```

This checks playable cities in database ID order. It counts playable and available pending photos toward the target. It tries `panoramax`, `mapillary360`, `mapillary` and `panoramax-all` in order until the target is met or the searches end. Review the results and repeat after rejections. Provider limits, duplicates and sparse coverage can leave a shortfall.

- Advance the zero-based offset by the batch size for the next group. Use `--russia` or `--world` in place of `--fill` to discover cities in index order. Omit `--target` for these imports. The CLI's `--world` index excludes Russia. The **World** game includes all playable cities.
- For recurring imports, mark enabled cities **Scheduled** in Admin. Use a host scheduler to run `docker compose exec -T web python manage.py catalog --scheduled --cities 5` from the repository root. Cities with no prior run come first, followed by the oldest runs.
- For the complete list of options, run `docker compose exec web python manage.py catalog --help`.
