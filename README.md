# Transitous GTFS and NeTEx Archive

## Overview

This repository builds and publishes dated snapshots of every static public transport timetable feed (GTFS and NeTEx) served by the [Transitous](https://transitous.org/) project ([source repository](https://github.com/public-transport/transitous)). The pipeline publishes snapshots to Zenodo on a monthly schedule. It also supports a one-off backfill of 2026 snapshots from a weekly mirror maintained by a Transitous contributor ([transitous#1617](https://github.com/public-transport/transitous/issues/1617)).

### Problem

OpenStreetMap preserves historical street networks, but public transport timetables rarely stay online after they expire. Once an operator replaces a GTFS feed, older schedules often disappear. Researchers who study changes in public transport accessibility over time therefore lack reproducible historical inputs.

### Existing services

- **[Transitland](https://www.transit.land/):** Archives historical feeds, but [restricts access to older versions](https://github.com/transitland/transitland/discussions/362) to specific tiers and users.
- **[Mobility Database](https://mobilitydatabase.org/):** Acts mainly as a feed catalog rather than a long-term historical archive.
- **[Bus Open Data Service (UK) on Zenodo](https://zenodo.org/records/14779119):** Publishes dated Zenodo snapshots for the United Kingdom, but does not cover other countries.

### Approach

This project adapts the Zenodo snapshot pattern from the [Bus Open Data Service archive](https://zenodo.org/records/14779119) to global Transitous feeds. The pipeline:

1. Downloads every static GTFS and NeTEx feed listed in the Transitous directories without modifying the feed files.
2. Preserves the Transitous `license.json` attribution list alongside each snapshot.
3. Publishes each dated snapshot as a new version on Zenodo with a persistent DOI and machine-readable metadata.

## Two Zenodo records

The archive maintains two separate Zenodo records, one for each feed variant:

| Record | Live source URL | Content |
|---|---|---|
| Processed feeds | `https://api.transitous.org/gtfs/` | Feeds prepared by [Transitous](https://github.com/public-transport/transitous). Transitous cleans most GTFS feeds with [gtfsclean](https://github.com/public-transport/gtfsclean) (a fork of gtfstidy), which fixes ZIP structure, checks for `(0, 0)` coordinates, drops trips with unrealistic speeds, and applies per-feed error fixes, shape removal, or agency filtering. NeTEx feeds and feeds with `use-gtfsclean` set to `false` skip gtfsclean. [MOTIS](https://github.com/motis-project/motis), the routing engine behind <https://api.transitous.org>, uses these feeds for routing. MOTIS does not change the feed files; during the import it applies the `config.yml` settings and Lua scripts (`transitous_scripts.zip`) to its own copy of the data. |
| Unprocessed source feeds | `https://api.transitous.org/source-data/raw/` | Feeds as Transitous downloaded them from upstream publishers, before running [gtfsclean](https://github.com/public-transport/gtfsclean) or per-feed CSV quote fixes. |

Each Zenodo version of a record holds one dated snapshot. The 2026 backfill reads the weekly mirror at <https://mirror.traines.eu/transitous-gtfs/>, which holds processed feeds before `2026-10-07` and unprocessed source feeds from `2026-10-07` onward. After the backfill finishes, a monthly GitHub Actions workflow archives both live sources.

## Contents of a version

- `feeds_*.zip`: Uncompressed ZIP shards containing unchanged feed files, grouped by the first letter of each feed's region code (`feeds_a.zip` through `feeds_z.zip`, plus `feeds_misc.zip` if needed). Zenodo allows at most 100 files per record, so the archiver cannot upload one file per feed.
- `catalog.csv`: One row per feed with its shard name, byte offset, byte length, SHA-256 checksum, licence and attribution fields, upstream source URL, service date range, GTFS row counts, and stop bounding box. One HTTP Range request fetches one feed.
- `license.json`: Unchanged copy of the Transitous licence list for the snapshot.
- `01_LICENSE.md`: Per-feed licence and attribution statements generated from `license.json`.
- `config.yml` and `transitous_scripts.zip`: MOTIS import configuration and per-feed Lua scripts from Transitous, included when the source provides them.
- `00_README.md`, `datapackage.json` (Frictionless Data Package v2), `croissant.json` (Croissant 1.1), `CITATION.cff`, and `sha256sums.txt`. The uploader writes the reserved Zenodo DOI into these files before upload.
- `transitous_archive.py` and `download_all.sh`: Download scripts included in every version.

## Downloading data from the archive

Run `src/transitous_archive.py` to list versions or download selected feeds:

```sh
python3 src/transitous_archive.py versions --concept CONCEPT_ID
python3 src/transitous_archive.py get --concept CONCEPT_ID --date 2026-03-15 --country DE --out feeds/
```

The `get` command picks the latest snapshot on or before the requested date. It downloads only the byte ranges of the selected feeds with HTTP Range requests and verifies each file's SHA-256 checksum. The copies of `transitous_archive.py` and `download_all.sh` inside a published Zenodo version already store that record's ID, so `--concept` is not needed there. Run `transitous_archive.py download-all` on any system (including Windows), or run `sh download_all.sh` on macOS or Linux, to download and verify every file in a version.

## Running the archiver

Install [uv](https://github.com/astral-sh/uv) and then run `uv sync` to install the Python dependencies.

```sh
# Build one version into a new, empty directory (never reuse a directory)
uv run python -m src.archive -o build/processed               # live processed feeds
uv run python -m src.archive -o build/raw --live-raw          # live unprocessed source feeds
uv run python -m src.archive -o build/2026-01-19 --mirror-snapshot 2026-01-19   # mirror, processed

# Raw mirror snapshots have no license.json: pass the matching copy and its origin
uv run python -m src.archive -o build/2026-11-30 --mirror-snapshot 2026-11-30 \
  --license-json provenance/license-api-gtfs-20261130.json \
  --license-origin "https://api.transitous.org/gtfs/license.json (Last-Modified Mon, 30 Nov 2026 03:08:48 GMT)"

# Build a small test slice (marked as partial; production Zenodo uploads reject it)
uv run python -m src.archive -o build/md --country MD

# Upload a version (reads ZENODO_TOKEN from .env or the environment)
uv run python -m src.zenodo_upload build/md --sandbox --new-record --publish
uv run python -m src.zenodo_upload build/processed --publish        # uses ZENODO_CONCEPT_ID_PROCESSED
uv run python -m src.zenodo_upload --discard-draft RECORD_ID        # delete a draft after an interrupted upload
uv run python -m src.zenodo_upload --add-variant-link RECORD_ID COMPANION_DOI   # link a first version to the other record
```

Each version records the newest [Transitous](https://github.com/public-transport/transitous) commit on its capture date in `datapackage.json` (`transitous_snapshot.software`) and `00_README.md`. Each processed version also records the newest [gtfsclean](https://github.com/public-transport/gtfsclean) commit on its capture date. Transitous does not publish which build processed each feed, so these commits give the latest software state that Transitous could have used rather than proof of the exact commit.

### Upload safety rules

`src/zenodo_upload.py` enforces these rules before creating or publishing a draft:

- Production Zenodo rejects partial test builds (`--country`, `--shard`, or `--limit`).
- Uploads stop if no concept ID is provided, unless you pass `--new-record` for the first version of a record.
- The concept ID must match the build's variant (`processed` or `raw`).
- The snapshot date must be newer than the record's newest published version. Zenodo marks the last-created version as latest, so run backfills from oldest snapshot to newest.
- The uploader sends only files listed in `sha256sums.txt` (plus `sha256sums.txt` itself). Any extra or missing file stops the upload.
- A failed upload discards its draft so that an open draft does not block the next version. In GitHub Actions, a cleanup step discards the draft after a cancelled or timed-out job. If cleanup fails, run `--discard-draft`.
- After a discarded new-version draft, Zenodo returns HTTP 410 on the concept ID and concept DOI landing page until the next version is published (reproduced on the Zenodo sandbox in December 2026). Both the uploader and `transitous_archive.py` fall back to Zenodo search to find the newest published version. Publish the retry soon to restore the concept endpoint.

### GitHub Actions

The workflow `.github/workflows/archive.yml` builds one version, verifies every catalogued byte range, validates the metadata with `tests/validate_metadata.sh`, and optionally uploads to Zenodo. Workflow inputs: `source` (`live-processed`, `live-raw`, or `mirror`), `mirror_snapshot`, `license_json_url`, `license_origin`, `country`, `upload`, `publish`, and `new_record`.

- **Backfill order:** Start one manual run per snapshot, oldest first. Wait for each run to finish before starting the next because GitHub Actions keeps only one waiting run in the concurrency group. Publish the first unprocessed version before running the processed backfill, and set `ZENODO_CONCEPT_DOI_RAW` so that every processed version links to the unprocessed record. After the processed record exists, add its concept DOI to that first unprocessed version with `--add-variant-link`. That command changes only the Zenodo metadata. It does not change published files such as `00_README.md`. Zenodo lets the owner replace files for 30 days after publication; after that, only Zenodo support can change them.
- **Monthly schedule:** Runs on the 2nd of each month for both live sources when the repository variable `ENABLE_SCHEDULE` is set to `true`.
- **Published version log:** The workflow appends each published production version to `published_versions.csv`. This commit records published DOIs and keeps repository activity fresh so GitHub does not disable the schedule after 60 days.
- **Secrets and variables:** Set secret `ZENODO_TOKEN`. Set variables `ZENODO_SANDBOX` (`true` targets `sandbox.zenodo.org`), `ZENODO_CONCEPT_ID_PROCESSED`, `ZENODO_CONCEPT_ID_RAW`, `ZENODO_CONCEPT_DOI_PROCESSED`, `ZENODO_CONCEPT_DOI_RAW`, and `ENABLE_SCHEDULE`.

## Code

| File | Purpose |
|---|---|
| `src/archive.py` | Builds one version: lists feeds, downloads files with resumable `If-Range` requests, writes shards, and records byte ranges. |
| `src/feedstats.py` | Reads service dates, table row counts, and stop bounding boxes from GTFS feeds. |
| `src/metadata.py` | Writes `catalog.csv`, `00_README.md`, `datapackage.json`, `croissant.json`, `CITATION.cff`, and `sha256sums.txt`, and stamps DOIs before upload. |
| `src/zenodo_upload.py` | Uploads one version through the Zenodo (InvenioRDM) REST API with the safety checks above. |
| `src/discovery.py`, `src/audit.py` | Parses directory listings and the Transitous `license.json` list. |
| `src/transitous_archive.py`, `src/download_all.sh` | Download scripts shipped inside every version. |
| `zenodo_metadata.yaml` | Zenodo record metadata (title, rights, subjects, description, and method). |
| `provenance/` | Archived copies of `license.json` for raw mirror snapshots that do not include one. |

## Tests

- Run `uv run pytest tests` to test byte offsets (including ZIP64), download resume and changed-file handling, GTFS statistics, client filters, upload safety guards, and URL key redaction.
- Run `sh tests/validate_metadata.sh` inside a built version directory to validate `datapackage.json` (Data Package v2 schema and Frictionless), `croissant.json` (Croissant 1.1 validate and load), and `CITATION.cff`.
- Run `sh tests/sandbox_e2e.sh WORK_DIR` (requires a sandbox `ZENODO_TOKEN` in `.env`) to publish small test versions to `sandbox.zenodo.org` and check version ordering, date selection, range downloads, `download_all.sh`, and DOI stamping.
- GitHub Actions CI (`.github/workflows/ci.yml`) runs unit tests and tests the download scripts on Linux against a sandbox record. The workflow `.github/workflows/ci-windows.yml` tests `src/transitous_archive.py` on Windows when that file changes.

## Licences

- **Repository code:** MIT (see `LICENSE`).
- **Archived feeds:** Each feed keeps the licence stated by its publisher, listed in `catalog.csv`, `license.json`, and `01_LICENSE.md` of each version. Some feeds restrict commercial use or require share-alike terms, and some feeds state no licence. No single licence covers all archived feeds.
- **Catalog, documentation, and metadata files:** CC0 1.0.
- **`license.json`:** CC0 1.0 from [Transitous](https://github.com/public-transport/transitous).
