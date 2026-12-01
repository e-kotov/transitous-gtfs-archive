#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Egor Kotov
"""
Download feeds from the Transitous GTFS Archive on Zenodo.

Picks the snapshot (version) for a date, selects feeds from its catalog.csv
and downloads only their bytes from the shard ZIPs with HTTP range requests,
checking every file's SHA-256. Python 3.8+, standard library only.

    python3 transitous_archive.py versions
    python3 transitous_archive.py list --country DE
    python3 transitous_archive.py get --date 2026-03-15 --country DE --out feeds/
    python3 transitous_archive.py get --feed de_DELFI --bbox 7.3,51.4,7.6,51.6

Inside a Zenodo record the IDs below point to that record; the copy in the
GitHub repository needs --record or --concept.
Source and issues: https://github.com/e-kotov/transitous-gtfs-archive
"""

import argparse
import csv
import fnmatch
import hashlib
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

USER_AGENT = "transitous-archive-client/1.0 (+https://github.com/e-kotov/transitous-gtfs-archive)"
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
    latest = get_json(f"{base}/api/records/{any_id}/versions/latest")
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


def resolve(args):
    """Return (base_url, selected version dict)."""
    base = "https://sandbox.zenodo.org" if args.sandbox else (args.zenodo_url or ZENODO_URL)
    family = args.concept or args.record or CONCEPT_ID or RECORD_ID
    if not family:
        sys.exit("Give --record or --concept (the Zenodo record ID or the concept ID of all versions).")
    if args.record and not (args.date or args.version):
        return base, {"record_id": str(args.record), "version": "?"}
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
    for row in rows:
        name = row["archive_filename"]
        if countries and row["region_code"].split("-")[0].upper() not in countries \
                and row.get("country_code", "").upper() not in countries:
            continue
        if regions and row["region_code"] not in regions:
            continue
        if args.feed and not any(
                name == f or name.split(".")[0] == f or fnmatch.fnmatch(name, f) for f in args.feed):
            continue
        if args.search:
            hay = " ".join(row.get(k, "") for k in ("archive_filename", "feed_name", "publisher_name")).lower()
            if args.search.lower() not in hay:
                continue
        if box and not _intersects(row, box):
            continue
        if args.active_on and not (row["service_start"] and row["service_end"]
                                   and row["service_start"] <= args.active_on <= row["service_end"]):
            continue
        out.append(row)
    return out


# ---------------------------------------------------------------- download

def stream_range(url, group, out_dir):
    """Stream one byte range to disk, cutting it into the feeds it contains.

    Feeds are written to a .part file, hashed on the fly and renamed only if
    the SHA-256 matches, so memory use stays small even for multi-GB feeds.
    """
    failed = 0
    with _request(url, {"Range": f"bytes={group['start']}-{group['end']}"}) as r:
        if r.status != 206:
            raise RuntimeError(f"range request not honoured (HTTP {r.status})")
        pos = group["start"]

        def skip(n):
            nonlocal pos
            while n:
                block = r.read(min(n, 1 << 20))
                if not block:
                    raise RuntimeError("connection closed early")
                n -= len(block)
                pos += len(block)

        for row in group["rows"]:       # sorted by offset, non-overlapping
            skip(int(row["offset"]) - pos)
            dest = out_dir / row["archive_filename"]
            part = dest.with_name(dest.name + ".part")
            h, left = hashlib.sha256(), int(row["length"])
            with open(part, "wb") as f:
                while left:
                    block = r.read(min(left, 1 << 20))
                    if not block:
                        raise RuntimeError("connection closed early")
                    f.write(block)
                    h.update(block)
                    left -= len(block)
                    pos += len(block)
            if h.hexdigest() != row["sha256"]:
                part.unlink()
                print(f"  FAILED checksum {row['archive_filename']}")
                failed += 1
                continue
            part.replace(dest)
            print(f"  ok {row['archive_filename']}")
    return failed


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def download(base, record_id, rows, out_dir):
    """Fetch selected feeds by byte range, grouped per shard; verify SHA-256."""
    out_dir.mkdir(parents=True, exist_ok=True)
    todo = []
    for row in rows:
        dest = out_dir / row["archive_filename"]
        if dest.exists() and _sha256(dest) == row["sha256"]:
            print(f"  ok (already here) {row['archive_filename']}")
            continue
        todo.append(row)
    todo.sort(key=lambda r: (r["shard_file"], int(r["offset"])))
    # Merge feeds that sit close together in the same shard into one request
    groups = []
    for row in todo:
        start, end = int(row["offset"]), int(row["offset"]) + int(row["length"]) - 1
        if groups and groups[-1]["shard"] == row["shard_file"] and start - groups[-1]["end"] <= MERGE_GAP \
                and groups[-1]["end"] - groups[-1]["start"] < (512 << 20):
            groups[-1]["end"] = max(groups[-1]["end"], end)
            groups[-1]["rows"].append(row)
        else:
            groups.append({"shard": row["shard_file"], "start": start, "end": end, "rows": [row]})
    failed = 0
    for g in groups:
        size = g["end"] - g["start"] + 1
        print(f"  fetching {len(g['rows'])} feed(s), {size / 1e6:.1f} MB from {g['shard']}")
        try:
            failed += stream_range(file_url(base, record_id, g["shard"]), g, out_dir)
        except (OSError, RuntimeError, urllib.error.URLError) as e:
            print(f"  FAILED {g['shard']} bytes {g['start']}-{g['end']}: {e}")
            failed += len(g["rows"])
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
        p.add_argument("--record", help="Zenodo record ID of one version")
        p.add_argument("--concept", help="Zenodo concept ID (all versions)")
        p.add_argument("--sandbox", action="store_true", help="use sandbox.zenodo.org")
        p.add_argument("--zenodo-url", help=argparse.SUPPRESS)
        if not selecting:
            return
        p.add_argument("--date", help="use the latest snapshot on or before this date (YYYY-MM-DD)")
        p.add_argument("--version", help="use this snapshot (its date, YYYY-MM-DD)")
        p.add_argument("--country", help="ISO country code(s), comma-separated, e.g. DE,AT")
        p.add_argument("--region", help="Transitous region code(s), e.g. au-nsw")
        p.add_argument("--feed", action="append", help="file name, name without extension, or glob; repeatable")
        p.add_argument("--search", help="text in file name, feed name or publisher")
        p.add_argument("--bbox", help="min_lon,min_lat,max_lon,max_lat: feeds whose stops overlap the box")
        p.add_argument("--active-on", help="feeds with service on this date (YYYY-MM-DD)")

    common(sub.add_parser("versions", help="list snapshots"), selecting=False)
    common(sub.add_parser("list", help="list feeds matching the filters"))
    g = sub.add_parser("get", help="download feeds matching the filters")
    common(g)
    g.add_argument("--out", default="transitous_feeds", help="output folder (a subfolder per version is used)")
    g.add_argument("--all", action="store_true", help="allow downloading every feed when no filter is given")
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
    failed = download(base, version["record_id"], rows, out)
    # Keep the catalog rows of what was downloaded, for provenance
    with open(out / "catalog_selection.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["archive_filename"])
        w.writeheader()
        w.writerows(rows)
    print(f"Done: {len(rows) - failed} feeds in {out}" + (f", {failed} FAILED" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
