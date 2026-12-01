# Transitous GTFS Archiver

## 📖 Project Context & Rationale
This project automates the creation of regular (weekly/monthly) snapshots of the global GTFS data aggregated by [Transitous](https://transitous.org/).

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

## ⚙️ Architecture & Constraints

### Workflow
### Deployment
Uploads use the Zenodo InvenioRDM REST API directly (`src/zenodo_upload.py`); no Zenodo client library is needed.

GitHub Actions (`.github/workflows/archive.yml`) builds one Zenodo version per run. There are two Zenodo records: **processed feeds** (`https://api.transitous.org/gtfs/`) and **unprocessed source feeds** (`https://api.transitous.org/source-data/raw/`). The monthly schedule archives both; it stays disabled until the 2026 backfill from the weekly mirror is published.
1.  **Trigger:** GitHub Actions (Cron Schedule).
2.  **Fetch:** Download GTFS feeds from `https://api.transitous.org/gtfs/` (Directory-based discovery).
3.  **Package:** Bundle feeds + License Metadata + Readme.
4.  **Publish:** Upload as a new version to the Zenodo Dataset.

### Critical Constraints
*   **Disk Space:** The dataset is ~10GB. The GitHub Actions disk cleanup hack provides ~55GB of available space on standard runners.
    *   *Strategy:* Download all feeds to local storage, then upload them individually to Zenodo. Individual file uploads ensure we don't hit zipping disk limits and provide better granularity for the archive.
*   **Licensing:** Data is aggregated from various sources.
    *   *Strategy:* The archive includes the original `license.json` to ensure proper attribution. We archive all feeds discovered in Transitous to preserve historical data. Individal license terms apply.

---

## 🛠️ Development Roadmap (Conductor Instructions)

### Phase 1: Research & Validation (Pre-Code)
*   [x] **Audit Script:** Create a script to parse `https://api.transitous.org/gtfs/license.json`.
    *   *Task:* Verify that all feeds are accounted for in the metadata.
    *   *Output:* A catalog of all feeds including their license metadata.
*   [x] **Storage Logic PoC:** Create a small test script that verifies `zipfile` can append to an archive while deleting the source file, ensuring disk usage remains flat.

### Phase 2: Project Scaffolding
*   [x] Initialize repo with `src/`, `.gitignore`, and `requirements.txt` (`requests`, `tqdm`).
*   [x] Create a `docs/` folder and save the original PDF report/findings there for posterity.

### Phase 3: The "Smart" Downloader (`src/archive.py`)
*   [x] Implement `FeedArchiver` class.
*   [x] **Step A:** Fetch `license.json`. Parse for all available feeds.
*   [x] **Step B (The Loop):**
    *   Download Feed X via `wget` or `requests`.
    *   Verify integrity (size > 0).
    *   Append to `snapshot_YYYY_MM_DD.zip`.
    *   **Delete** the source file immediately.
*   [x] **Step C:** Include the `license.json` and a generated `README_SNAPSHOT.md` inside the zip.

### Phase 4: Zenodo Integration (`src/zenodo.py`)
*   [x] **Authentication:** Use `ZENODO_TOKEN` (env var).
*   [x] **Version Management:**
    *   GET the latest deposition.
    *   POST to `/depositions/:id/actions/newversion`.
*   [x] **Upload:** Stream the large `snapshot.zip` to the new bucket URL.
*   [x] **Publish:** POST to `/depositions/:id/actions/publish`.

### Phase 5: Automation (`.github/workflows/archive.yml`)
*   [x] Schedule: `cron: '0 2 * * 1'` (Weekly, Monday at 2AM).
*   [x] Secrets: `ZENODO_TOKEN`, `ZENODO_DEPOSITION_ID`.
*   [x] **Timeout:** Explicitly set `timeout-minutes: 360` (Max allowed by GitHub Free Tier).

---

## ⚖️ Licensing
*   **Code:** MIT License.
*   **Data:** The archive is a **collection** of third-party data.
    *   The Zenodo record is licensed as "Other (Open)" or "Various".
    *   Users must refer to the included `license.json` for individual feed terms.

---

## 💻 Developer Guide

### Local Setup
This project uses **[uv](https://github.com/astral-sh/uv)** for fast Python package management.

1.  **Install `uv`** (if not already installed):
    ```bash
    curl -LsSf https://astral.sh/uv/install.sh | sh
    ```

2.  **Install dependencies**:
    ```bash
    uv sync
    ```

3.  **Run Tests**:
    ```bash
    uv run pytest tests/
    ```

---

## 📜 Scripts Reference

### Pipeline (`src/`)

| Module | Purpose |
|--------|---------|
| `archive.py` | Builds one version: discovers feeds, downloads them, writes uncompressed shards and records each feed's byte range. |
| `feedstats.py` | Per-feed service dates, counts and stop bounding box for `catalog.csv`. |
| `metadata.py` | `catalog.csv`, README, `datapackage.json`, `croissant.json`, `CITATION.cff`, `sha256sums.txt`; stamps the reserved DOI before upload. |
| `zenodo_upload.py` | Uploads a version through the Zenodo (InvenioRDM) API: draft, DOI reservation, stamping, files, metadata, optional publish. |
| `audit.py`, `discovery.py` | Licence list and directory listing parsing. |

### Shipped in every record

| Script | Purpose |
|--------|---------|
| `transitous_archive.py` | Python 3.8+, standard library only. `versions`, `list`, `get`: pick a snapshot by date, filter by country, region, feed, text, bounding box or service date, download only those feeds by HTTP range request and verify SHA-256. |
| `download_all.sh` | Download and verify a whole version (curl, sha256sum/shasum). |
| `download_all.ps1` | The same for Windows PowerShell 5.1 and PowerShell 7. |

The copies in a record have that record's ID filled in; the repository copies need `--record`/`--concept`.

### Tests

- `uv run pytest tests` — unit tests (offsets incl. ZIP64, statistics, client selection).
- `sh tests/sandbox_e2e.sh WORK_DIR` — publishes two small versions on sandbox.zenodo.org and checks date selection, range downloads, `download_all.sh` and DOI stamping (needs a sandbox token in `.env`).
- CI (`.github/workflows/ci.yml`) runs the unit tests and the download scripts on Linux and Windows against a published sandbox record.

---

## 🚀 Usage

### Download Feeds (Dry Run)
```bash
uv run python -m src.archive --dry-run
```

### Download Feeds (Full)
```bash
uv run python -m src.archive -o dist/archive
```

### Download Specific Country
```bash
uv run python -m src.archive -o dist/test --country LI
```

### Download Specific Shard (Targeted)
```bash
uv run python -m src.archive -o dist/archive --shard feeds_abc.zip
```

### Upload to Zenodo (Sandbox)
```bash
# Token is loaded from .env automatically
uv run python src/zenodo_upload.py dist/archive --sandbox --publish
```

### Archive Live Unprocessed Feeds
```bash
uv run python -m src.archive -o dist/raw --live-raw
```

### Archive a Weekly Mirror Snapshot (Backfill)
```bash
# Processed feeds (mirror snapshots before 2026-10-07)
uv run python -m src.archive -o dist/2026-01-19 --mirror-snapshot 2026-01-19
# Raw snapshots carry no license.json: pass the matching licence list and its origin
uv run python -m src.archive -o dist/2026-11-30 --mirror-snapshot 2026-11-30 \
  --license-json license-api-gtfs-20261130.json \
  --license-origin "https://api.transitous.org/gtfs/license.json (Last-Modified Mon, 30 Nov 2026 03:08:48 GMT)"
```
Backfill **oldest snapshot first, one run at a time**: Zenodo makes the last-created version "latest", and an upload fails while the previous version is still an unpublished draft. In GitHub Actions, run the workflow with `source=mirror` and `mirror_snapshot=YYYY-MM-DD`; without `upload` it only builds and verifies.

### Upload New Version (Production)
```bash
export ZENODO_CONCEPT_ID_PROCESSED=12345  # concept ID of the processed-feeds record
export ZENODO_CONCEPT_ID_RAW=67890        # concept ID of the raw-feeds record
uv run python src/zenodo_upload.py dist/archive --publish
```

---

## 🔧 CLI Reference

### `src/archive.py`
```
-o, --output-dir  Output directory (default: dist/archive)
-l, --limit       Limit number of feeds (for testing)
-c, --country     Filter by country code (e.g. LI, DE, US)
-s, --shard       Filter by shard filename (e.g. feeds_abc.zip)
--dry-run         Print what would be done without downloading
-q, --quiet       Suppress progress output
--live-raw        Archive the unprocessed feeds (api.transitous.org/source-data/raw/)
--mirror-snapshot YYYY-MM-DD   Archive a dated weekly mirror snapshot
--license-json    Path or URL of the licence list (needed for raw mirror snapshots)
--license-origin  Where a local licence list came from (recorded instead of its path)
--snapshot-date   Override the capture date recorded as the version
--variant         processed or raw (normally inferred)
--workers         Shards downloaded in parallel (default 4; 1 for the mirror)
```

### `src/zenodo_upload.py`
```
<directory>       Directory containing files to upload (required)
--concept-id      Existing concept ID for versioning
--sandbox         Use sandbox.zenodo.org for testing
--publish         Publish immediately (otherwise leaves a draft for review)
```
Without `--concept-id`, the variant's `ZENODO_CONCEPT_ID_PROCESSED` / `ZENODO_CONCEPT_ID_RAW` is used; if that is unset, a new record is created.

---

## 🔐 Environment Variables

Create a `.env` file in the project root:

```env
ZENODO_TOKEN=your_api_token_here
ZENODO_SANDBOX=true  # Optional: use Sandbox by default
ZENODO_CONCEPT_ID_PROCESSED=  # Optional: concept of the processed-feeds record
ZENODO_CONCEPT_ID_RAW=        # Optional: concept of the raw-feeds record
ZENODO_CONCEPT_DOI_PROCESSED= # Optional: links the raw record to the processed one (isVariantFormOf)
ZENODO_CONCEPT_DOI_RAW=       # Optional: links the processed record to the raw one
```

The scripts automatically load these via `python-dotenv`.

---

### Zenodo Integration Testing
To test uploads without affecting the production dataset, use the Zenodo Sandbox.

1.  **Create a Sandbox Token**:
    *   Go to [sandbox.zenodo.org/account/settings/applications/tokens/new/](https://sandbox.zenodo.org/account/settings/applications/tokens/new/).
    *   Create a token with `deposit:write` and `deposit:actions` scopes.

2.  **Run Test Script**:
    ```bash
    sh tests/sandbox_e2e.sh /tmp/transitous-e2e
    ```
    This publishes two small versions and checks date selection, range downloads and DOI stamping.



# Preview of content of https://api.transitous.org/gtfs/

You will need to get a list of files save as CSV and find total size of all files for planning.

Index of /
../
data/                                              19-Jan-2026 01:15                   -
delay-tracker/                                     15-Sep-2025 15:47                   -
gps-collector/                                     15-Sep-2025 15:48                   -
scripts/                                           19-Jan-2026 01:00                   -
ae_Dubai-RTA.gtfs.zip                              30-Dec-2025 19:56            14481006
al_tirana.gtfs.zip                                 16-Jan-2026 17:06             2321260
at_Linz-AG-2026.gtfs.zip                           16-Jan-2026 01:19             4297052
at_PTA-Carinthia-Flex-2026.gtfs.zip                18-Jan-2026 14:44            40442867
at_PTA-Eastern-Region-Flex-2026.gtfs.zip           18-Jan-2026 14:44           152192823
at_PTA-Salzburg-Flex-2026.gtfs.zip                 18-Jan-2026 14:44            32262047
at_PTA-Styria-Flex-2026.gtfs.zip                   18-Jan-2026 01:01            80853324
at_PTA-Tyrol-2026.gtfs.zip                         18-Jan-2026 14:49            59320123
at_PTA-Upper-Austria-Flex-2026.gtfs.zip            17-Jan-2026 01:06            50700131
at_PTA-Vorarlberg-Flex-2026.gtfs.zip               18-Jan-2026 01:01            16409678
at_Railway-Current-Reference-Data-2026.gtfs.zip    18-Jan-2026 14:48           144890430
au-nsw_Transport-for-New-South-Wales-GSBC001.gt..> 06-Oct-2025 20:21             4859905
au-nsw_Transport-for-New-South-Wales-GSBC002.gt..> 06-Oct-2025 20:22             7595467
au-nsw_Transport-for-New-South-Wales-GSBC003.gt..> 06-Oct-2025 20:22             5217931
au-nsw_Transport-for-New-South-Wales-GSBC004.gt..> 06-Oct-2025 20:22             5640346
.... more lines
us_flixbus.gtfs.zip                                19-Jan-2026 01:01             8027607
xk_Trainkos.gtfs.zip                               20-Jun-2025 13:40               39484


Transitous docs
https://transitous.org/doc/

Also

Running a transitous instance locally
Running a local instance of the transitous setup can be useful for debugging. The easiest way is to use the same container image that we use for fetching and importing the data on the CI.

First, ensure that you have the Git submodules:

git submodule update --remote --checkout --init
Proceed by building the container:

podman build ci/container/ -t transitous -f ci/container/Containerfile
Enter the container:

podman run -it -p 8080:8080 -v $PWD:/transitous:Z --userns=keep-id -w /transitous transitous
Now inside the container, you can download and post-process the feeds you want.

./src/fetch.py feeds/<region>.json
If you want to download all of them instead, you can use mkdir -p out && cd out && wget --mirror -l 1 --no-parent --no-directories --accept gtfs.zip -e robots=off https://api.transitous.org/gtfs/ to download the postprocessed files from the Transitous server, or ./ci/fetch-feeds.py timer to process them yourself. However, importing all feeds will take about half an hour even on powerful hardware.

The out/ directory should now contain a number of zip files.

In addition to those, you also need a background map. Importing the entire planet would take too long, so for now, use a smaller region. You can find working map pbf downloads at Geofabrik. You can click on the region names to find downloads for smaller subregions.

Then download the chosen region:

wget https://download.geofabrik.de/europe/germany/berlin-latest.osm.pbf -P out
In order to start motis, we need a config file listing all the feeds we want to use. You can generate one using our script:

./src/generate-motis-config.py --skip-missing-files
The generated config file still needs a small adjustment. Edit the line in out/config.yml that starts with osm: to point to your map, and remove the coastline option in tiles.

You can then go to the out directory, import everything and start motis:

cd out
motis import
motis server
Once it's done, the motis web interface should be reachable on localhost:8080.

But we don't need to run motis, we just need to download the feeds and license.json
