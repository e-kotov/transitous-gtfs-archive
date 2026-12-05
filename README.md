# Transitous GTFS and NeTEx Archive

This project keeps dated copies of the public transport timetables (GTFS and NeTEx feeds) that [Transitous](https://transitous.org/) collects from publishers worldwide, and publishes them on Zenodo. Publishers usually delete old timetables when they publish new ones. With this archive, researchers can use the timetables of a past date again, for example to repeat a routing or accessibility analysis. A series of snapshots also shows how public transport service changes over the years, for example in frequency, coverage or travel times.

## Why this archive

OpenStreetMap keeps old versions of street networks, but old timetables usually go offline. Some services keep old timetables:

- [Mobility Database](https://mobilitydatabase.org/) checks GTFS feeds every day and stores a new version when a feed changes. It also holds the older [TransitFeeds](https://mobilitydatabase.org/faq) data. It has no NeTEx feeds and no DOIs, and you download old versions one feed at a time.
- [Transitland](https://www.transit.land/) archives GTFS feeds, but [limits access to older versions](https://github.com/transitland/transitland/discussions/362).
- The [Bus Open Data Service archive on Zenodo](https://zenodo.org/records/14779119) covers local GTFS timetables for Great Britain until June 2023.

This archive adds:

- a Zenodo version with its own DOI for each date, so a study can cite the exact timetables it used;
- the full set of Transitous feeds of that date with one command, and single feeds through HTTP range requests;
- the processed feeds with the MOTIS settings and scripts, and the unprocessed source feeds, so you can rebuild the Transitous routing data of a past date;
- NeTEx feeds.

This archive does not replace these services. It starts in 2026, captures the feeds once a month and has no real-time feeds.

## Two Zenodo records

- **Processed feeds** come from <https://api.transitous.org/gtfs/>. Transitous repairs CSV quoting in some feeds. Then it cleans most GTFS feeds with [gtfsclean](https://github.com/public-transport/gtfsclean), a fork of gtfstidy. Transitous uses these feeds for routing with [MOTIS](https://github.com/motis-project/motis) at <https://api.transitous.org>. MOTIS does not change the feed files.
- **Unprocessed source feeds** come from <https://api.transitous.org/source-data/raw/>. Transitous stores these files as it downloaded them from the publishers, before any cleaning.

Each Zenodo version of a record contains one snapshot. The README of each version explains the processing in detail. Processed feeds: https://doi.org/10.5281/zenodo.24837569. Unprocessed source feeds: https://doi.org/10.5281/zenodo.24841930.

## Contents of a version

- `feeds_*.zip`: the feed files, unchanged, in uncompressed ZIP shards by the first letter of the region code.
- `catalog.csv`: one row per feed, with its position in the shard, SHA-256 checksum, licence, source URL, service dates and stop bounding box.
- `not_archived.csv`: files on the source server that this version leaves out because Transitous did not use them, with the reason.
- `license.json` and `01_LICENSE.md`: the licence and attribution of each feed.
- `config.yml` and `transitous_scripts.zip`: the MOTIS import settings and Lua scripts of Transitous, when the source provides them.
- `00_README.md`, `datapackage.json`, `croissant.json`, `CITATION.cff` and `sha256sums.txt`: documentation and metadata.
- `transitous_archive.py` and `download_all.sh`: download scripts.

## Download feeds

`src/transitous_archive.py` needs only Python 3. It downloads only the feeds you select and checks their SHA-256 checksums:

```sh
python3 src/transitous_archive.py versions --concept CONCEPT_ID
python3 src/transitous_archive.py get --concept CONCEPT_ID --date 2026-03-15 --country DE --out feeds/
```

`get` uses the newest snapshot on or before the date you give. The copy of the script in a Zenodo version already knows its record, so `--concept` is not necessary there. To download a full version, use `transitous_archive.py download-all` (all systems, including Windows) or `sh download_all.sh` (macOS and Linux).

## Old and unused feeds

Each version holds the newest file that Transitous had on the capture date; Transitous did not necessarily download it that month. `source_last_modified` in `catalog.csv` shows when each file last changed, and a `service_end` before the capture date means that the timetable had expired.

Each version leaves out files that Transitous did not use on the capture date, as far as the Transitous records show. A file is left out only when they all agree: its source is skipped or no longer in the Transitous feed list (feeds/*.json) at the capture date, and was already skipped or absent in the same way seven days earlier (so the import that the Transitous routers served did not use it either), the Transitous licence list (`license.json`, written at most two days before the capture time) does not include it, and the MOTIS configuration of the import (`config.yml`, where the source has one) does not name it. These are mostly expired feeds, feeds that Transitous could not download, and old files that stayed on the server after their source was removed. Files with an unclear status are kept. If the licence list is newer than the capture time, more than two days older, or of unknown time, or a feed list or registry cannot be read, the version keeps every file; its `00_README.md` says which applies. `not_archived.csv` lists the left-out files with the reason.

## Overlapping feeds

Some feeds contain the same trips, for example a national feed and a city feed. MOTIS, with the Transitous settings (`merge_dupes_intra_src` and `merge_dupes_inter_src` in the Transitous `config.yml`), merges these duplicates when it imports the feeds. Other routing engines may keep both copies. R5, for example, loads each feed separately. Duplicate trips can make counts of departures and service frequencies too high. If you do not use MOTIS with these settings, select the feeds for your area or remove duplicates first.

## Licences

- **Archived feeds:** each feed keeps the licence of its publisher, as listed in `catalog.csv`, `license.json` and `01_LICENSE.md`. Some feeds do not allow commercial use, some require share-alike, and some state no licence. No single licence covers all feeds.
- **Catalog, documentation and metadata:** CC0 1.0.
- **`license.json`:** CC0 1.0, from [Transitous](https://github.com/public-transport/transitous).
- **Code in this repository:** MIT (see `LICENSE`).

## Maintain the archive

To build, upload and schedule versions, see [MAINTAINING.md](MAINTAINING.md).
