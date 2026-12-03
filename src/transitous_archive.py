#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Egor Kotov
"""
Download public transport timetable feeds from the Transitous GTFS and NeTEx Archive on Zenodo.

This script selects a snapshot version by date, filters feeds from catalog.csv,
downloads only the byte ranges of the selected feeds from the ZIP shards, and
verifies the SHA-256 checksum of every downloaded file. It requires Python 3.8
or newer and uses only the standard library.

    python3 transitous_archive.py versions
    python3 transitous_archive.py list --country DE
    python3 transitous_archive.py get --date 2026-03-15 --country DE --out feeds/
    python3 transitous_archive.py get --feed de_DELFI --bbox 7.3,51.4,7.6,51.6
    python3 transitous_archive.py download-all --date 2026-03-15 --out snapshot/

The copy shipped inside a Zenodo version already contains that record's IDs.
The copy in the GitHub repository requires --record or --concept.
Source and issues: https://github.com/e-kotov/transitous-gtfs-netex-archive
"""

import argparse
import csv
import datetime
import fnmatch
import hashlib
import http.client
import io
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

RECORD_ID = ""     # this version's Zenodo record ID (filled in at upload)
CONCEPT_ID = ""    # ID shared by all versions of this record
ZENODO_URL = "https://zenodo.org"

USER_AGENT = "transitous-archive-client/1.0 (+https://github.com/e-kotov/transitous-gtfs-netex-archive)"
MERGE_GAP = 1 << 20   # fetch neighbouring feeds in one request if less than 1 MiB apart
RETRIES = 4


# ---------------------------------------------------------------- HTTP

def _request(url, headers=None):
    hdrs = {"User-Agent": USER_AGENT}
    hdrs.update(headers or {})
    for attempt in range(RETRIES):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=hdrs), timeout=120)
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and attempt < RETRIES - 1:
                time.sleep(2 ** attempt * 5)
                continue
            raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt < RETRIES - 1:
                time.sleep(2 ** attempt * 5)
                continue
            raise


def get_json(url):
    with _request(url, {"Accept": "application/json"}) as r:
        return json.load(r)


def get_bytes(url, start=None, end=None):
    """Whole file, or bytes start..end inclusive (server must honour Range)."""
    headers = {} if start is None else {"Range": f"bytes={start}-{end}"}
    with _request(url, headers) as r:
        data = r.read()
        if start is not None:
            if r.status != 206 or len(data) != end - start + 1:
                raise RuntimeError(f"range request not honoured for {url} (HTTP {r.status}, {len(data)} bytes)")
        return data


def file_url(base, record_id, name):
    return f"{base}/api/records/{record_id}/files/{name}/content"


# ---------------------------------------------------------------- versions

def list_versions(base, any_id):
    """All published versions of the record family, sorted by snapshot date.

    any_id may be a record ID or the concept ID; /versions needs a record ID,
    and /versions/latest accepts both.
    """
    try:
        latest = get_json(f"{base}/api/records/{any_id}/versions/latest")
    except urllib.error.HTTPError as e:
        # Zenodo answers 410 on the concept ID for a while after an unpublished
        # draft of a new version was discarded; search still finds the versions
        if e.code != 410:
            raise
        hits = get_json(f"{base}/api/records?q=parent.id:{any_id}&allversions=true&sort=newest&size=1")["hits"]["hits"]
        if not hits:
            raise
        latest = hits[0]
    # 25 per page is the limit for anonymous requests
    url = f"{base}/api/records/{latest['id']}/versions?size=25"
    versions = []
    while url:
        page = get_json(url)
        for hit in page["hits"]["hits"]:
            meta = hit.get("metadata", {})
            versions.append({
                "record_id": str(hit["id"]),
                "version": meta.get("version", ""),
                "title": meta.get("title", ""),
                "published": meta.get("publication_date", ""),
                "doi": hit.get("doi") or hit.get("pids", {}).get("doi", {}).get("identifier", ""),
            })
        url = page.get("links", {}).get("next")
    # Zenodo orders by creation; the snapshot date is the version string
    return sorted(versions, key=lambda v: v["version"])


def pick_version(versions, date=None, version=None):
    if version:
        match = [v for v in versions if v["version"] == version]
        if not match:
            sys.exit(f"No version {version}. Available: {', '.join(v['version'] for v in versions)}")
        return match[0]
    if date:
        earlier = [v for v in versions if v["version"] <= date]
        if not earlier:
            sys.exit(f"No snapshot on or before {date}; the first is {versions[0]['version']}.")
        return earlier[-1]
    return versions[-1]


def iso_date(text):
    """argparse type: a real calendar date written YYYY-MM-DD (string comparison relies on it)."""
    try:
        return datetime.date.fromisoformat(text).isoformat() if len(text) == 10 else _bad_date(text)
    except ValueError:
        return _bad_date(text)


def _bad_date(text):
    raise argparse.ArgumentTypeError(f"{text!r} is not a date written YYYY-MM-DD")


def resolve(args):
    """Return (base_url, selected version dict)."""
    base = "https://sandbox.zenodo.org" if args.sandbox else (args.zenodo_url or ZENODO_URL)
    family = args.concept or args.record or CONCEPT_ID or RECORD_ID
    if not family:
        sys.exit("Give --record or --concept (the Zenodo record ID or the concept ID of all versions).")
    if args.record and not (args.date or args.version):
        meta = get_json(f"{base}/api/records/{args.record}").get("metadata", {})
        return base, {"record_id": str(args.record), "version": meta.get("version") or f"record-{args.record}"}
    versions = list_versions(base, family)
    if not versions:
        sys.exit("No published versions found.")
    return base, pick_version(versions, args.date, args.version)


# ---------------------------------------------------------------- catalog

def load_catalog(base, record_id):
    text = get_bytes(file_url(base, record_id, "catalog.csv")).decode("utf-8")
    return list(csv.DictReader(io.StringIO(text)))


def _intersects(row, box):
    try:
        w, s, e, n = (float(row[k]) for k in ("min_lon", "min_lat", "max_lon", "max_lat"))
    except (KeyError, ValueError):
        return False
    bw, bs, be, bn = box
    return w <= be and e >= bw and s <= bn and n >= bs


def select(rows, args):
    out = []
    countries = {c.strip().upper() for c in (args.country or "").split(",") if c.strip()}
    regions = {r.strip().lower() for r in (args.region or "").split(",") if r.strip()}
    box = [float(x) for x in args.bbox.split(",")] if args.bbox else None
    if box and len(box) != 4:
        sys.exit("--bbox needs four numbers: min_lon,min_lat,max_lon,max_lat")
    unknown = 0   # feeds that --bbox or --active-on cannot judge (no stops or dates, e.g. NeTEx)
    for row in rows:
        name = row["archive_filename"]
        if countries and row["region_code"].split("-")[0].upper() not in countries \
                and row.get("country_code", "").upper() not in countries:
            continue
        if regions and row["region_code"] not in regions:
            continue
        stem = name[:-len(".gtfs.zip")] if name.endswith(".gtfs.zip") else \
            name[:-len(".netex.zip")] if name.endswith(".netex.zip") else name
        if args.feed and not any(name == f or stem == f or fnmatch.fnmatch(name, f) for f in args.feed):
            continue
        if args.search:
            hay = " ".join(row.get(k, "") for k in ("archive_filename", "feed_name", "publisher_name")).lower()
            if args.search.lower() not in hay:
                continue
        if box and not all(row.get(k) for k in ("min_lon", "min_lat", "max_lon", "max_lat")):
            unknown += 1
            continue
        if box and not _intersects(row, box):
            continue
        if args.active_on and not (row.get("service_start") and row.get("service_end")):
            unknown += 1
            continue
        if args.active_on and not (row["service_start"] <= args.active_on <= row["service_end"]):
            continue
        out.append(row)
    if unknown:
        print(f"Note: {unknown} feeds have no stop coordinates or service dates (for example NeTEx feeds), so "
              "--bbox or --active-on left them out. Select them with --country, --region or --feed.", file=sys.stderr)
    return out


# ---------------------------------------------------------------- download

def stream_range(url, group, out_dir, done):
    """Stream one byte range to disk, cutting it into the feeds it contains.

    Feeds are written to a .part file, hashed on the fly and renamed only if
    the SHA-256 matches, so memory use stays small even for multi-GB feeds.
    Names of verified feeds are added to `done`.
    """
    with _request(url, {"Range": f"bytes={group['start']}-{group['end']}"}) as r:
        if r.status != 206:
            raise RuntimeError(f"range request not honoured (HTTP {r.status})")
        pos = group["start"]

        def read(n):
            nonlocal pos
            block = r.read(min(n, 1 << 20))
            if not block:
                raise RuntimeError("connection closed early")
            pos += len(block)
            return block

        for row in group["rows"]:       # sorted by offset, non-overlapping
            gap = int(row["offset"]) - pos
            while gap:
                gap -= len(read(gap))
            dest = out_dir / row["archive_filename"]
            part = dest.with_name(dest.name + ".part")
            h, left = hashlib.sha256(), int(row["length"])
            try:
                with open(part, "wb") as f:
                    while left:
                        block = read(left)
                        f.write(block)
                        h.update(block)
                        left -= len(block)
            except BaseException:
                part.unlink()
                raise
            if h.hexdigest() != row["sha256"]:
                part.unlink()
                print(f"  FAILED checksum {row['archive_filename']}")
                continue
            part.replace(dest)
            done.add(row["archive_filename"])
            print(f"  ok {row['archive_filename']}")


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


MAX_GROUP = 512 << 20   # merged requests stay below 512 MB (a single larger feed is fetched alone)


def _groups(rows, merge=True):
    """Merge feeds that sit close together in the same shard into one request."""
    groups = []
    for row in sorted(rows, key=lambda r: (r["shard_file"], int(r["offset"]))):
        start, end = int(row["offset"]), int(row["offset"]) + int(row["length"]) - 1
        g = groups[-1] if groups else None
        if merge and g and g["shard"] == row["shard_file"] and start - g["end"] <= MERGE_GAP \
                and max(g["end"], end) - g["start"] < MAX_GROUP:
            g["end"] = max(g["end"], end)
            g["rows"].append(row)
        else:
            groups.append({"shard": row["shard_file"], "start": start, "end": end, "rows": [row]})
    return groups


def download(base, record_id, rows, out_dir):
    """Fetch selected feeds by byte range, grouped per shard; verify SHA-256.

    Returns the names of the feeds that are present and verified. Feeds of a
    request that broke off are retried one by one.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    done, todo = set(), []
    for row in rows:
        dest = out_dir / row["archive_filename"]
        if int(row["length"]) == 0 and row["sha256"] == hashlib.sha256(b"").hexdigest():
            dest.write_bytes(b"")
            done.add(row["archive_filename"])
        elif dest.exists() and _sha256(dest) == row["sha256"]:
            print(f"  ok (already here) {row['archive_filename']}")
            done.add(row["archive_filename"])
        else:
            todo.append(row)
    for attempt in range(2):
        for g in _groups(todo, merge=attempt == 0):   # the retry fetches each feed on its own
            print(f"  fetching {len(g['rows'])} feed(s), {(g['end'] - g['start'] + 1) / 1e6:.1f} MB from {g['shard']}")
            try:
                stream_range(file_url(base, record_id, g["shard"]), g, out_dir, done)
            except (OSError, RuntimeError, urllib.error.URLError, http.client.HTTPException) as e:
                print(f"  interrupted {g['shard']} bytes {g['start']}-{g['end']}: {e}")
        todo = [r for r in todo if r["archive_filename"] not in done]
        if not todo:
            break
        if attempt == 0:
            print(f"  retrying {len(todo)} feed(s) one by one")
    for r in todo:
        print(f"  FAILED {r['archive_filename']}")
    return done


def fetch_file(url, dest, sha256):
    """Download one whole record file to dest and check its SHA-256.

    Resumes a broken transfer from its .part file: files of a published
    Zenodo version never change, so the bytes already received stay valid.
    """
    part = dest.with_name(dest.name + ".part")
    for attempt in range(RETRIES):
        have = part.stat().st_size if part.exists() else 0
        try:
            with _request(url, {"Range": f"bytes={have}-"} if have else None) as r:
                if have and r.status != 206:
                    have = 0                      # server sent the whole file
                total = r.headers.get("Content-Range", "").rpartition("/")[2] if have \
                    else r.headers.get("Content-Length", "")
                with open(part, "ab" if have else "wb") as f:
                    while True:
                        block = r.read(1 << 20)
                        if not block:
                            break
                        f.write(block)
            if total.isdigit() and part.stat().st_size < int(total):
                raise ConnectionError(f"got {part.stat().st_size} of {total} bytes")
        except (OSError, urllib.error.URLError, http.client.HTTPException) as e:
            print(f"  {dest.name}: interrupted ({e}); resuming")
            time.sleep(2 ** attempt * 5)
            continue
        if _sha256(part) == sha256:
            part.replace(dest)
            return True
        part.unlink()                             # wrong bytes: start again
    return False


def download_all(base, record_id, out_dir):
    """Download and verify every file of one version, as listed in sha256sums.txt."""
    out_dir.mkdir(parents=True, exist_ok=True)
    sums = get_bytes(file_url(base, record_id, "sha256sums.txt"))
    (out_dir / "sha256sums.txt").write_bytes(sums)
    entries = [line.split(None, 1) for line in sums.decode("utf-8").splitlines() if line.strip()]
    failed = 0
    for sha256, name in entries:
        name = name.strip()
        dest = out_dir / name
        if dest.exists() and _sha256(dest) == sha256:
            print(f"  ok (already here) {name}")
            continue
        print(f"  downloading {name}")
        if fetch_file(file_url(base, record_id, name), dest, sha256):
            print(f"  ok {name}")
        else:
            print(f"  FAILED {name}")
            failed += 1
    return failed


# ---------------------------------------------------------------- CLI

def main(argv=None):
    # Windows consoles often use a code page without characters such as "ș"
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)

    def common(p, selecting=True):
        p.add_argument("--record", help="Zenodo record ID for a single version.")
        p.add_argument("--concept", help="Zenodo concept ID shared by all versions of a record.")
        p.add_argument("--sandbox", action="store_true", help="Query sandbox.zenodo.org instead of zenodo.org.")
        p.add_argument("--zenodo-url", help=argparse.SUPPRESS)
        if not selecting:
            return
        p.add_argument("--date", type=iso_date, help="Select the latest snapshot on or before this date (YYYY-MM-DD).")
        p.add_argument("--version", type=iso_date, help="Select the exact snapshot with this date (YYYY-MM-DD).")
        p.add_argument("--country", help="Filter by comma-separated ISO 3166-1 alpha-2 country codes, for example DE,AT.")
        p.add_argument("--region", help="Filter by comma-separated Transitous region codes, for example au-nsw.")
        p.add_argument("--feed", action="append", help="Filter by archive file name, stem without extension, or glob pattern (repeatable).")
        p.add_argument("--search", help="Match text in archive_filename, feed_name, or publisher_name.")
        p.add_argument("--bbox", help="Filter to feeds whose stop bounding box overlaps min_lon,min_lat,max_lon,max_lat.")
        p.add_argument("--active-on", type=iso_date,
                       help="Filter to feeds whose service period (service_start to service_end) includes "
                            "this date (YYYY-MM-DD). Does not check weekdays or holiday exceptions.")

    common(sub.add_parser("versions", help="List all published snapshots of the record."), selecting=False)
    common(sub.add_parser("list", help="List feeds in a snapshot that match the filters."))
    g = sub.add_parser("get", help="Download and verify feeds that match the filters.")
    common(g)
    g.add_argument("--out", default="transitous_feeds", help="Output directory (the client creates a subfolder named after the snapshot date).")
    g.add_argument("--all", action="store_true", help="Download every feed in the snapshot when no filter is set.")
    a = sub.add_parser("download-all", help="Download and verify every file in one version (all shards and metadata).")
    common(a, selecting=False)
    a.add_argument("--date", type=iso_date, help="Select the latest snapshot on or before this date (YYYY-MM-DD).")
    a.add_argument("--version", type=iso_date, help="Select the exact snapshot with this date (YYYY-MM-DD).")
    a.add_argument("--out", default="transitous_archive", help="Output directory (the client creates a subfolder named after the snapshot date).")
    args = ap.parse_args(argv)

    if args.command == "versions":
        base = "https://sandbox.zenodo.org" if args.sandbox else (args.zenodo_url or ZENODO_URL)
        family = args.concept or args.record or CONCEPT_ID or RECORD_ID
        if not family:
            sys.exit("Give --record or --concept.")
        for v in list_versions(base, family):
            print(f"{v['version']}  record {v['record_id']}  doi {v['doi']}  published {v['published']}")
        return 0

    base, version = resolve(args)
    if args.command == "download-all":
        out = Path(args.out) / version["version"]
        print(f"Snapshot {version['version']} (record {version['record_id']}) -> {out}")
        failed = download_all(base, version["record_id"], out)
        print(f"Done: all files verified in {out}" if not failed else f"{failed} file(s) FAILED")
        return 1 if failed else 0
    rows = select(load_catalog(base, version["record_id"]), args)
    filters = any(getattr(args, k) for k in ("country", "region", "feed", "search", "bbox", "active_on"))
    print(f"Snapshot {version['version']} (record {version['record_id']}): {len(rows)} feeds selected, "
          f"{sum(int(r['length']) for r in rows) / 1e9:.2f} GB")
    if args.command == "list":
        for r in rows:
            print(f"{r['archive_filename']:60s} {int(r['length']) / 1e6:9.1f} MB  "
                  f"{r['service_start'] or '?':10s} to {r['service_end'] or '?':10s}  "
                  f"{r['license_spdx'] or r['license_url'] or 'no licence stated'}")
        return 0
    if not filters and not args.all:
        sys.exit("No filter given; add --all to download every feed of this snapshot.")
    out = Path(args.out) / version["version"]
    done = download(base, version["record_id"], rows, out)
    # Keep the catalog rows of what was downloaded and verified, for provenance
    got = [r for r in rows if r["archive_filename"] in done]
    with open(out / "catalog_selection.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["archive_filename"])
        w.writeheader()
        w.writerows(got)
    failed = len(rows) - len(got)
    print(f"Done: {len(got)} feeds in {out}" + (f", {failed} FAILED" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
