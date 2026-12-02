"""Byte offsets, feed statistics and the download client's selection logic."""

import argparse
import hashlib
import zipfile

import pytest

from src import transitous_archive as client
from src.archive import locate_members
from src.feedstats import bbox, gtfs_stats


def _gtfs(path, stops):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("agency.txt", "agency_id,agency_name\na,A\n")
        z.writestr("routes.txt", "route_id\nr1\nr2\n")
        z.writestr("trips.txt", "trip_id\nt1\n")
        z.writestr("calendar.txt", "service_id,start_date,end_date\ns,20260105,20260630\n")
        z.writestr("calendar_dates.txt", "service_id,date,exception_type\ns,20260801,1\ns,20250101,2\n"
                   "s,20260231,1\ns,99991231,1\n")
        z.writestr("stops.txt", "stop_id,stop_lat,stop_lon\n" +
                   "".join(f"s{i},{lat},{lon}\n" for i, (lat, lon) in enumerate(stops)))


@pytest.mark.parametrize("force_zip64", [False, True])
def test_offsets_point_at_original_bytes(tmp_path, force_zip64):
    feeds = {"de_a.gtfs.zip": b"A" * 1000, "de_ä.gtfs.zip": bytes(range(256)) * 7}
    metas = {n: {"checksum": hashlib.sha256(b).hexdigest()} for n, b in feeds.items()}
    shard = tmp_path / "feeds_def.zip"
    with zipfile.ZipFile(shard, "w", zipfile.ZIP_STORED) as zf:
        for name, data in feeds.items():
            with zf.open(zipfile.ZipInfo(name), "w", force_zip64=force_zip64) as dst:
                dst.write(data)
    locate_members(shard, metas)
    raw = shard.read_bytes()
    for name, data in feeds.items():
        m = metas[name]
        assert raw[m["offset"]:m["offset"] + m["length"]] == data


def test_locate_members_rejects_mismatch(tmp_path):
    shard = tmp_path / "feeds_abc.zip"
    with zipfile.ZipFile(shard, "w", zipfile.ZIP_STORED) as zf:
        zf.writestr("at_x.gtfs.zip", b"real bytes")
    with pytest.raises(ValueError):
        locate_members(shard, {"at_x.gtfs.zip": {"checksum": "0" * 64}})


def test_gtfs_stats(tmp_path):
    p = tmp_path / "md_x.gtfs.zip"
    _gtfs(p, [(47.0, 28.8), (46.5, 29.1), (0, 0), ("", "")])
    s = gtfs_stats(p)
    assert s["parse_status"] == "ok"
    # calendar_dates removals (exception_type 2) do not extend the range
    assert (s["service_start"], s["service_end"]) == ("2026-01-05", "2026-08-01")
    assert (s["agency_count"], s["route_count"], s["trip_count"], s["stop_count"]) == (1, 2, 1, 4)
    # (0, 0) placeholders and empty coordinates are ignored
    assert (s["min_lon"], s["min_lat"], s["max_lon"], s["max_lat"]) == (28.8, 46.5, 29.1, 47.0)


def test_gtfs_stats_bad_inputs(tmp_path):
    bad = tmp_path / "xx_bad.gtfs.zip"
    bad.write_bytes(b"not a zip")
    assert gtfs_stats(bad)["parse_status"] == "bad_zip"
    netex = tmp_path / "fr_x.netex.zip"
    netex.write_bytes(b"")
    assert gtfs_stats(netex)["parse_status"] == "not_parsed_netex"


def test_bbox_trims_outliers_only_for_large_feeds():
    lons = [10.0 + i / 1000 for i in range(2000)] + [159.0]
    lats = [50.0] * 2000 + [0.0]
    assert bbox(lons, lats)[2] < 13            # the stop at 159 E is ignored
    assert bbox([10.0, 159.0], [50.0, 0.0]) == (10.0, 0.0, 159.0, 50.0)   # small feed: exact


def test_pick_version_by_snapshot_date_not_creation_order():
    vs = sorted([{"version": "2026-03-02"}, {"version": "2026-01-19"}, {"version": "2026-11-30"}],
                key=lambda v: v["version"])
    assert client.pick_version(vs)["version"] == "2026-11-30"
    assert client.pick_version(vs, date="2026-02-01")["version"] == "2026-01-19"
    assert client.pick_version(vs, date="2026-03-02")["version"] == "2026-03-02"
    with pytest.raises(SystemExit):
        client.pick_version(vs, date="2025-12-31")


def _args(**kw):
    base = dict(country=None, region=None, feed=None, search=None, bbox=None, active_on=None)
    base.update(kw)
    return argparse.Namespace(**base)


ROWS = [
    {"archive_filename": "de_DELFI.gtfs.zip", "region_code": "de", "country_code": "DE", "feed_name": "DELFI",
     "publisher_name": "", "min_lon": "6", "min_lat": "47", "max_lon": "15", "max_lat": "55",
     "service_start": "2026-01-01", "service_end": "2026-06-30"},
    {"archive_filename": "au-nsw_x.gtfs.zip", "region_code": "au-nsw", "country_code": "AU", "feed_name": "NSW",
     "publisher_name": "TfNSW", "min_lon": "", "min_lat": "", "max_lon": "", "max_lat": "",
     "service_start": "", "service_end": ""},
]


def test_select_filters():
    names = lambda a: [r["archive_filename"] for r in client.select(ROWS, a)]
    assert names(_args(country="au")) == ["au-nsw_x.gtfs.zip"]
    assert names(_args(region="au-nsw")) == ["au-nsw_x.gtfs.zip"]
    assert names(_args(feed=["de_DELFI"])) == ["de_DELFI.gtfs.zip"]
    assert names(_args(feed=["*.gtfs.zip"])) == ["de_DELFI.gtfs.zip", "au-nsw_x.gtfs.zip"]
    assert names(_args(search="tfnsw")) == ["au-nsw_x.gtfs.zip"]
    assert names(_args(bbox="7.3,51.4,7.6,51.6")) == ["de_DELFI.gtfs.zip"]   # Dortmund
    assert names(_args(active_on="2026-07-01")) == []
    assert names(_args(active_on="2026-03-15")) == ["de_DELFI.gtfs.zip"]


def _flaky_server(versions, calls):
    """HTTP server whose first transfer breaks off halfway. `versions` lists the
    file served on each request (a change between requests simulates an update
    on the server); ETag and If-Range behave as in nginx."""
    import http.server
    import threading

    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def do_GET(self):
            payload = versions[min(len(calls), len(versions) - 1)]
            etag = '"%s"' % hashlib.sha256(payload).hexdigest()[:16]
            rng = self.headers.get("Range")
            if rng and self.headers.get("If-Range") not in (None, etag):
                rng = None                          # changed file: send it whole
            start = int(rng.split("=")[1].split("-")[0]) if rng else 0
            calls.append(start)
            body = payload[start:]
            self.send_response(206 if rng else 200)
            if rng:
                self.send_header("Content-Range", f"bytes {start}-{len(payload) - 1}/{len(payload)}")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("ETag", etag)
            self.end_headers()
            if len(calls) == 1:                     # first transfer: stop halfway
                self.wfile.write(body[: len(body) // 2])
                self.wfile.flush()
                self.connection.shutdown(2)
                return
            self.wfile.write(body)

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def test_download_resumes_after_broken_connection(tmp_path):
    """A server that drops the first transfer halfway: the file must still complete."""
    import src.archive as archive
    payload = bytes(range(256)) * 4096          # 1 MiB
    calls = []
    server = _flaky_server([payload], calls)
    try:
        archive.RETRY_DELAY = 0
        dest = tmp_path / "x.gtfs.zip"
        digest = archive.download_file(f"http://127.0.0.1:{server.server_port}/x", dest)
    finally:
        server.shutdown()
    assert dest.read_bytes() == payload
    assert digest == hashlib.sha256(payload).hexdigest()
    assert calls[0] == 0 and calls[1] > 0        # second request resumed, did not restart


def test_download_restarts_when_file_changed_during_resume(tmp_path):
    """Same length, new content after the break: never join old start to new end."""
    import src.archive as archive
    old = bytes(range(256)) * 4096
    new = bytes(reversed(range(256))) * 4096
    calls = []
    server = _flaky_server([old, new], calls)
    try:
        archive.RETRY_DELAY = 0
        dest = tmp_path / "x.gtfs.zip"
        digest = archive.download_file(f"http://127.0.0.1:{server.server_port}/x", dest)
    finally:
        server.shutdown()
    assert dest.read_bytes() == new
    assert digest == hashlib.sha256(new).hexdigest()
    assert calls == [0, 0]                       # If-Range failed, so the second request was whole


def test_dates_must_be_iso():
    assert client.iso_date("2026-01-15") == "2026-01-15"
    for bad in ("2026-1-15", "2026-02-30", "15.01.2026", "2026-01-15T00:00"):
        with pytest.raises(argparse.ArgumentTypeError):
            client.iso_date(bad)


def test_feed_name_with_dots():
    rows = [dict(ROWS[0], archive_filename="es_Ferry-Fred.Olsen.gtfs.zip")]
    assert len(client.select(rows, _args(feed=["es_Ferry-Fred.Olsen"]))) == 1


def test_merged_requests_stay_bounded():
    mb = 1 << 20
    rows = [{"shard_file": "s.zip", "offset": "0", "length": str(500 * mb)},
            {"shard_file": "s.zip", "offset": str(500 * mb), "length": str(2048 * mb)},
            {"shard_file": "s.zip", "offset": str(2548 * mb), "length": "10"}]
    groups = client._groups(rows)
    assert [len(g["rows"]) for g in groups] == [1, 1, 1]
    assert all(g["end"] - g["start"] < client.MAX_GROUP or len(g["rows"]) == 1 for g in groups)
    small = [{"shard_file": "s.zip", "offset": str(i * 100), "length": "100"} for i in range(5)]
    assert len(client._groups(small)) == 1 and len(client._groups(small, merge=False)) == 5


def _built_version(tmp_path, scope="complete"):
    """A tiny but complete version directory, as archive.py writes it."""
    from src import metadata
    d = tmp_path / "v"
    d.mkdir(parents=True)
    feed = tmp_path / "md_x.gtfs.zip"
    _gtfs(feed, [(47.0, 28.8)])
    with zipfile.ZipFile(d / "feeds_mno.zip", "w", zipfile.ZIP_STORED) as zf:
        zf.write(feed, "md_x.gtfs.zip")
    meta = {"archive_filename": "md_x.gtfs.zip", "shard_file": "feeds_mno.zip", "in_license_list": True,
            "checksum": hashlib.sha256(feed.read_bytes()).hexdigest(), "parse_status": "ok",
            "source": "https://example.org/feed.zip?api_key=SECRET123&x=1"}
    from src.archive import locate_members
    locate_members(d / "feeds_mno.zip", {"md_x.gtfs.zip": meta})
    metadata.write_catalog(d / "catalog.csv", [meta])
    (d / "license.json").write_text("[]")
    (d / "01_LICENSE.md").write_text("x")
    prov = {"snapshot_date": "2026-11-30", "source_url": "https://example.org/", "variant": "raw",
            "variant_description": "Raw.", "license_source": "https://example.org/license.json (Last-Modified x)",
            "license_sha256": "0" * 64, "archived_at": "2026-12-01T00:00:00+00:00", "scope": scope,
            "feeds_archived": 1}
    metadata.write_all(d, prov)
    return d


def test_upload_refuses_partial_builds_and_stray_files(tmp_path):
    from src import zenodo_upload as zu
    d = _built_version(tmp_path, scope="partial: country=MD")
    with pytest.raises(RuntimeError, match="partial test build"):
        zu.upload_directory(d, zu.PRODUCTION, "token", None, new_record=True)
    d2 = _built_version(tmp_path / "b")
    assert {p.name for p in zu.upload_files(d2)} >= {"catalog.csv", "feeds_mno.zip", "sha256sums.txt"}
    (d2 / "feeds_abc.zip").write_bytes(b"stale shard from an earlier build")
    with pytest.raises(RuntimeError, match="unexpected"):
        zu.upload_files(d2)


def test_catalog_redacts_keys_and_keeps_attribution(tmp_path):
    from src import metadata
    d = _built_version(tmp_path)
    row = metadata.read_catalog(d / "catalog.csv")[0]
    assert "SECRET123" not in row["source_url"] and "api_key=REDACTED&x=1" in row["source_url"]
    assert "attribution_text" in row and "file_licenses" in row
    import json
    dp = json.loads((d / "datapackage.json").read_text())
    assert [l["name"] for l in dp["licenses"]] == ["various"]
    assert dp["sources"][1]["path"] == "https://example.org/license.json"
    assert "license:" not in (d / "CITATION.cff").read_text()


def test_client_download_all_resumes_whole_files(tmp_path):
    """download-all fetches whole record files; a broken transfer resumes."""
    payload = bytes(range(256)) * 4096
    calls = []
    server = _flaky_server([payload], calls)
    try:
        client.RETRIES, sleep = 3, client.time.sleep
        client.time.sleep = lambda s: None
        ok = client.fetch_file(f"http://127.0.0.1:{server.server_port}/f", tmp_path / "f.zip",
                               hashlib.sha256(payload).hexdigest())
    finally:
        client.time.sleep = sleep
        server.shutdown()
    assert ok and (tmp_path / "f.zip").read_bytes() == payload
    assert calls[0] == 0 and calls[1] > 0


def test_software_lookup_failure_does_not_stop_build(monkeypatch):
    from src import archive
    import requests

    def boom(*a, **k):
        raise requests.ConnectionError("no network")
    monkeypatch.setattr(archive.requests, "get", boom)
    monkeypatch.setattr(archive.time, "sleep", lambda s: None)
    sw = archive.software_state("2026-10-05T23:59:59Z", "processed")
    assert sw["transitous"]["commit"] is None and "no network" in sw["transitous"]["error"]
    assert sw["gtfsclean"]["commit"] is None
    assert "gtfsclean" not in archive.software_state("2026-11-30T23:59:59Z", "raw")


def test_companion_doi_must_match_target():
    from src.zenodo_upload import PRODUCTION, SANDBOX, check_companion_doi
    check_companion_doi("10.5281/zenodo.123", PRODUCTION)
    check_companion_doi("10.5072/zenodo.123", SANDBOX)
    for doi, base in [("10.5072/zenodo.123", PRODUCTION),        # sandbox DOI left over after the switch
                      ("10.5281/zenodo.123", SANDBOX),
                      ("https://doi.org/10.5281/zenodo.123", PRODUCTION),
                      ("10.5281/zenodo.123 ", PRODUCTION), ("", PRODUCTION)]:
        with pytest.raises(RuntimeError):
            check_companion_doi(doi, base)
