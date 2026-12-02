# Transitous GTFS Archiver

## 📖 Project Context & Rationale
This project publishes monthly snapshots of every public transport timetable feed (GTFS, a few NeTEx) served by [Transitous](https://transitous.org/) on Zenodo, plus a one-off backfill of 2026 from a weekly mirror kept by a Transitous maintainer ([transitous#1617](https://github.com/public-transport/transitous/issues/1617)).

### The Problem
While OSM provides excellent historical snapshots, public transit schedules (GTFS) are ephemeral. Once a schedule expires, the data is often lost. This makes historical accessibility research (e.g., "How did transit times in Berlin change between 2023 and 2025?") difficult or impossible.

### Existing Solutions & Limitations
*   **[Transitland](https://www.transit.land/):** Archives feeds but [restricts access to historical versions](https://github.com/transitland/transitland/discussions/362) to specific tiers/users.
*   **[Mobility Database](https://mobilitydatabase.org/):** Primarily a catalog, not a deep historical archive.
*   **[Bus Open Data Service (UK)](https://zenodo.org/records/14779119):** A successful precedent on Zenodo, but limited to UK data.

### The Solution
This project follows the **[Bus Open Data Service Zenodo Strategy](https://zenodo.org/records/14779119)**. It creates a "never wrong" open archive by:
1.  Mirroring the community-driven [Transitous API](https://api.transitous.org/gtfs/) directory (100% coverage).
2.  Preserving the `license.json` metadata for attribution.
3.  Publishing to **Zenodo** (CERN) for permanent DOI minting and academic citation.

---

## Two Zenodo records

| Record | Source | Content |
|---|---|---|
| Processed feeds | `https://api.transitous.org/gtfs/` | The files Transitous routes on, after its cleaning (gtfsclean/gtfstidy). |
| Unprocessed source feeds | `https://api.transitous.org/source-data/raw/` | The files as Transitous downloaded them from the publishers. |

Each Zenodo version of a record is one dated snapshot. The 2026 backfill uses the weekly mirror at <https://mirror.traines.eu/transitous-gtfs/> (processed feeds before 2026-10-07, raw feeds from then on). After the backfill, a monthly GitHub Actions run archives both live sources.

## What a version contains

- `feeds_*.zip`: the feed files, unchanged, in uncompressed ZIP shards, one per first letter of the region code (`feeds_a.zip` ... `feeds_z.zip`). A Zenodo record holds at most 100 files, so one file per feed is not possible.
- `catalog.csv`: one row per feed with its shard, byte offset and length (one feed = one HTTP range request), SHA-256, licence and attribution fields, source, service period, counts and stop bounding box.
- `license.json` (the Transitous licence list, unchanged), `01_LICENSE.md` (rendered attribution), `config.yml` and `transitous_scripts.zip` where the source has them.
- `00_README.md`, `datapackage.json` (Data Package v2), `croissant.json` (Croissant 1.1), `CITATION.cff`, `sha256sums.txt`. The reserved DOI is written into these files before upload.
- Download scripts: `transitous_archive.py` (selected feeds, or the whole version with `download-all`) and `download_all.sh`.

## Getting data from the archive

```sh
python3 src/transitous_archive.py versions --concept CONCEPT_ID
python3 src/transitous_archive.py get --concept CONCEPT_ID --date 2026-03-15 --country DE --out feeds/
```

`get` picks the latest snapshot on or before the date, downloads only the selected feeds by byte range and checks each SHA-256. The copies inside a record already know their record, so `--concept` is not needed there. `transitous_archive.py download-all` (any system, including Windows) and `download_all.sh` (macOS, Linux) download and verify a whole version.

## Running the archiver

Requires [uv](https://github.com/astral-sh/uv): `uv sync`.

```sh
# Build one version into a new, empty directory (never reuse one)
uv run python -m src.archive -o build/processed               # live processed feeds
uv run python -m src.archive -o build/raw --live-raw          # live unprocessed feeds
uv run python -m src.archive -o build/2026-01-19 --mirror-snapshot 2026-01-19   # mirror, processed
# Raw mirror snapshots have no license.json: pass the matching copy and where it came from
uv run python -m src.archive -o build/2026-11-30 --mirror-snapshot 2026-11-30 \
  --license-json provenance/license-api-gtfs-20261130.json \
  --license-origin "https://api.transitous.org/gtfs/license.json (Last-Modified Mon, 30 Nov 2026 03:08:48 GMT)"
# A small test slice (recorded as partial; refused by production Zenodo)
uv run python -m src.archive -o build/md --country MD

# Upload (token from .env or the environment)
uv run python -m src.zenodo_upload build/md --sandbox --new-record --publish
uv run python -m src.zenodo_upload build/processed --publish        # uses ZENODO_CONCEPT_ID_PROCESSED
uv run python -m src.zenodo_upload --discard-draft RECORD_ID        # recovery after an interrupted upload
uv run python -m src.zenodo_upload --add-variant-link RECORD_ID COMPANION_DOI   # link a first version to the other record
```

Each version records the newest Transitous commit (and, for processed feeds, the newest gtfsclean commit) on its capture date in `datapackage.json` (`transitous_snapshot.software`) and `00_README.md`. Transitous does not publish which build processed a feed, so these are the latest states that can have been used, not proof of the exact one.

### Upload safety rules (enforced by `zenodo_upload.py`)

- A partial build (`--country`, `--shard`, `--limit`) never goes to production Zenodo.
- Without a concept ID it stops, unless `--new-record` is given (first version of a record only).
- The concept ID must belong to the record of the build's variant (processed or raw).
- A snapshot not newer than the record's newest version is refused: Zenodo makes the last-created version "latest", so the backfill must run oldest first.
- Only the files listed in `sha256sums.txt` are uploaded; any other file in the directory stops the upload.
- A failed upload discards its draft, because an open draft blocks the next version; after a cancelled or timed-out job a workflow step discards it. If that fails too, use `--discard-draft`.
- After a discarded new-version draft, Zenodo answers HTTP 410 on the record's concept ID (and its concept DOI landing page) until the next version is published (reproduced on the sandbox, December 2026). The uploader and the download client then find the newest version through Zenodo search; publish the retry soon.

### GitHub Actions

`.github/workflows/archive.yml` builds, verifies every byte range, validates the metadata (`tests/validate_metadata.sh`), and optionally uploads. Inputs: `source` (`live-processed`, `live-raw`, `mirror`), `mirror_snapshot`, `license_json_url`, `license_origin`, `country`, `upload`, `publish`, `new_record`.

- Backfill: one manual run per snapshot, oldest first, each started after the previous one finished (GitHub keeps only one waiting run). Publish the first raw version before the processed backfill and set `ZENODO_CONCEPT_DOI_RAW`: every processed version then links to the raw record. Afterwards, add the processed record's concept DOI to that first raw version with `--add-variant-link` (a metadata edit; its `00_README.md` cannot change and does not name the processed record).
- Monthly schedule (2nd of the month, both sources): off until the repository variable `ENABLE_SCHEDULE` is `true`.
- Each published production version is appended to `published_versions.csv` by the workflow. This also keeps the repository active; GitHub disables schedules after 60 days without activity.
- Secrets and variables: secret `ZENODO_TOKEN`; variables `ZENODO_SANDBOX` (`true` sends uploads to the sandbox), `ZENODO_CONCEPT_ID_PROCESSED`, `ZENODO_CONCEPT_ID_RAW`, `ZENODO_CONCEPT_DOI_PROCESSED`, `ZENODO_CONCEPT_DOI_RAW` (link the two records), `ENABLE_SCHEDULE`.

## Code

| File | Purpose |
|---|---|
| `src/archive.py` | Builds one version: lists feeds, downloads them (resumable, checked with If-Range), writes shards, records byte ranges. |
| `src/feedstats.py` | Service dates, counts and stop bounding box per feed. |
| `src/metadata.py` | Catalog, README, Data Package, Croissant, CITATION.cff, checksums; DOI stamping. |
| `src/zenodo_upload.py` | Upload through the Zenodo (InvenioRDM) API with the safety rules above. |
| `src/discovery.py`, `src/audit.py` | Directory listing and licence list parsing. |
| `src/transitous_archive.py`, `src/download_all.sh` | Download scripts shipped in every version. |
| `zenodo_metadata.yaml` | Zenodo record metadata (title, rights, subjects, description, method). |
| `provenance/` | Licence lists kept for raw mirror snapshots, which have none. |

## Tests

- `uv run pytest tests`: byte offsets (including ZIP64), resume and changed-file handling, statistics, client selection, upload guards, catalog redaction.
- `sh tests/validate_metadata.sh` inside a built version: Data Package v2 schema, frictionless, Croissant (validate and load), CITATION.cff.
- `sh tests/sandbox_e2e.sh WORK_DIR`: publishes small versions on sandbox.zenodo.org and checks version order, date selection, range downloads, `download_all.sh` and DOI stamping (needs a sandbox token in `.env`).
- CI (`.github/workflows/ci.yml`): unit tests, and this commit's download scripts on Linux against a sandbox record. `ci-windows.yml` runs the Python client on Windows when it changes.

## Licences

- **Code** in this repository: MIT (see `LICENSE`).
- **Archived feeds**: each feed keeps the licence its publisher stated (`catalog.csv`, `license.json`, `01_LICENSE.md` of each version). Some are non-commercial or share-alike, and some state no licence. No single licence covers the feeds.
- **Catalog, documentation and metadata files** of each version: CC0 1.0.
- `license.json` is CC0 1.0 from Transitous.
