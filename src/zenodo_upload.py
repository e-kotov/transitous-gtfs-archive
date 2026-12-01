#!/usr/bin/env python3
"""
Upload one archive version to Zenodo through the InvenioRDM REST API.

Order of operations, so that every file names its own DOI:
1. create a draft (a new version of the variant's record, or a new record);
2. reserve the DOI;
3. stamp README, CITATION.cff, datapackage.json, croissant.json and the
   download scripts with the DOI and record IDs, regenerate sha256sums.txt;
4. upload all files and check Zenodo's MD5 for each;
5. set the metadata (zenodo_metadata.yaml + this version's provenance);
6. publish only with --publish.

API: https://inveniordm.docs.cern.ch/reference/rest_api_drafts_records/
"""

import argparse
import copy
import hashlib
import html
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Optional

import requests
import yaml

from . import metadata

PRODUCTION = "https://zenodo.org"
SANDBOX = "https://sandbox.zenodo.org"
METADATA_FILE = Path(__file__).parent.parent / "zenodo_metadata.yaml"


class Zenodo:
    def __init__(self, base: str, token: str):
        self.base = base
        self.s = requests.Session()
        self.s.headers.update({"Authorization": f"Bearer {token}",
                               "Accept": "application/vnd.inveniordm.v1+json"})

    def _call(self, method: str, path: str, **kw) -> Dict:
        r = self.s.request(method, f"{self.base}/api{path}", timeout=kw.pop("timeout", 120), **kw)
        if r.status_code >= 400:
            raise RuntimeError(f"{method} {path}: HTTP {r.status_code}: {r.text[:500]}")
        return r.json() if r.content else {}

    def new_record(self) -> Dict:
        return self._call("POST", "/records", json={
            "metadata": {"title": "draft", "resource_type": {"id": "dataset"},
                         "publication_date": today(), "creators": [{"person_or_org": {
                             "type": "organizational", "name": "Transitous contributors"}}]},
            "files": {"enabled": True}, "access": {"record": "public", "files": "public"},
        })

    def new_version(self, concept_id: str) -> Dict:
        latest = self._call("GET", f"/records/{concept_id}/versions/latest")
        try:
            return self._call("POST", f"/records/{latest['id']}/versions")
        except RuntimeError as e:
            raise RuntimeError(f"{e}\nIs a previous version still an unpublished draft? Publish or "
                               "discard it on Zenodo first; versions must be created one at a time.")

    def versions(self, concept_id: str) -> list:
        """Version strings of all published versions of the record."""
        latest = self._call("GET", f"/records/{concept_id}/versions/latest")
        out, page = [], 1
        while True:
            res = self._call("GET", f"/records/{latest['id']}/versions", params={"size": 100, "page": page})
            out += [h["metadata"].get("version", "") for h in res["hits"]["hits"]]
            if len(out) >= res["hits"]["total"] or not res["hits"]["hits"]:
                return out
            page += 1

    def discard(self, rid: str) -> None:
        self.s.delete(f"{self.base}/api/records/{rid}/draft", timeout=120)

    def reserve_doi(self, rid: str) -> Dict:
        return self._call("POST", f"/records/{rid}/draft/pids/doi")

    def upload(self, rid: str, path: Path) -> None:
        key = path.name
        self._call("POST", f"/records/{rid}/draft/files", json=[{"key": key}])
        with open(path, "rb") as f:
            self._call("PUT", f"/records/{rid}/draft/files/{key}/content", data=f,
                       headers={"Content-Type": "application/octet-stream"}, timeout=6 * 3600)
        done = self._call("POST", f"/records/{rid}/draft/files/{key}/commit")
        local = "md5:" + md5_file(path)
        if done.get("checksum") != local:
            raise RuntimeError(f"{key}: Zenodo checksum {done.get('checksum')} != local {local}")

    def set_metadata(self, rid: str, draft: Dict, meta: Dict) -> Dict:
        body = {"metadata": meta, "files": {"enabled": True},
                "access": {"record": "public", "files": "public"}, "pids": draft.get("pids", {})}
        return self._call("PUT", f"/records/{rid}/draft", json=body)

    def publish(self, rid: str) -> Dict:
        return self._call("POST", f"/records/{rid}/draft/actions/publish", timeout=600)


def today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def md5_file(path: Path) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def build_metadata(prov: Dict, summary: Dict, companion_doi: Optional[str] = None) -> Dict:
    """Record metadata from zenodo_metadata.yaml plus this version's provenance."""
    cfg = yaml.safe_load(METADATA_FILE.read_text(encoding="utf-8"))
    variant = cfg["variants"][prov["variant"]]
    version = prov["snapshot_date"]
    this_version = (
        f"<h3>This version</h3><p>{summary['feeds']} feeds ({summary['gtfs']} GTFS, {summary['netex']} NeTEx) "
        f"from {summary['countries']} countries, captured on {html.escape(version)} from "
        f"<code>{html.escape(prov['source_url'])}</code>. Licence list: "
        f"<code>{html.escape(prov['license_source'])}</code>, included unchanged as <code>license.json</code>. "
        f"{summary['unlisted']} files are not in that list and {summary['no_license']} feeds state no licence; "
        f"see 00_README.md.</p>"
    )
    meta = {k: copy.deepcopy(cfg[k]) for k in
            ("resource_type", "publisher", "languages", "creators", "contributors", "rights", "subjects")}
    meta.update({
        "title": cfg["title"].format(variant_title=variant["title"], version=version),
        "publication_date": today(),
        "version": version,
        "description": variant["intro"] + cfg["description"] + this_version,
        "additional_descriptions": [{"description": cfg["method"], "type": {"id": "methods"}}],
        "dates": [{"date": version, "type": {"id": "collected"},
                   "description": "Date the feeds were captured from Transitous"}],
        "locations": {"features": [{
            "place": "Worldwide",
            "description": (f"Feeds from {summary['countries']} countries ({summary['regions']} Transitous regions)"
                            + (". Stop bounding boxes span longitude {:.2f} to {:.2f} and latitude {:.2f} to {:.2f}"
                               " (WGS 84)".format(summary['bbox'][0], summary['bbox'][2], summary['bbox'][1],
                                                  summary['bbox'][3]) if summary["bbox"] else "") + "."),
        }]},
    })
    related = copy.deepcopy(cfg["related_identifiers"])
    related.insert(0, {"identifier": prov["source_url"], "scheme": "url",
                       "relation_type": {"id": "isderivedfrom"}, "resource_type": {"id": "dataset"}})
    if companion_doi:
        related.append({"identifier": companion_doi, "scheme": "doi",
                        "relation_type": {"id": "isvariantformof"}, "resource_type": {"id": "dataset"}})
    meta["related_identifiers"] = related
    return meta


def upload_directory(directory: Path, base: str, token: str, concept_id: Optional[str],
                     publish: bool = False, companion_doi: Optional[str] = None,
                     new_record: bool = False, allow_older: bool = False) -> Dict:
    directory = Path(directory)
    prov = metadata.read_provenance(directory)
    zen = Zenodo(base, token)

    # Irreversible mistakes are refused here rather than noticed later
    if not concept_id and not new_record:
        raise RuntimeError("No concept ID for this variant. Pass --new-record only to start a new record.")
    if concept_id and new_record:
        raise RuntimeError("--new-record given together with a concept ID.")
    if concept_id and not allow_older:
        existing = zen.versions(concept_id)
        newest = max(existing) if existing else ""
        if prov["snapshot_date"] <= newest:
            raise RuntimeError(f"Snapshot {prov['snapshot_date']} is not newer than the record's newest "
                               f"version {newest}; Zenodo would list it as latest. Upload oldest first.")

    draft = zen.new_version(concept_id) if concept_id else zen.new_record()
    rid = str(draft["id"])
    try:
        return _fill_draft(zen, directory, prov, draft, rid, base, concept_id, publish, companion_doi)
    except BaseException:
        print(f"Upload failed; discarding draft {rid} so it does not block the next run")
        zen.discard(rid)
        raise


def _fill_draft(zen, directory, prov, draft, rid, base, concept_id, publish, companion_doi) -> Dict:
    print(f"Draft {rid} ({'new version of ' + concept_id if concept_id else 'new record'})")
    draft = zen.reserve_doi(rid)
    doi = draft["pids"]["doi"]["identifier"]
    ids = metadata.identifiers(base, rid, draft["parent"]["id"], doi)
    print(f"Reserved DOI {doi}; concept {ids['concept_id']}")

    metadata.stamp(directory, ids)
    files = sorted(p for p in directory.iterdir() if p.is_file() and not p.name.startswith("."))
    if len(files) > 100:
        raise RuntimeError(f"{len(files)} files; Zenodo allows 100 per record")
    for path in files:
        print(f"Uploading {path.name} ({path.stat().st_size / 1e6:.1f} MB)")
        zen.upload(rid, path)

    summary = metadata._summary(prov, metadata.read_catalog(directory / "catalog.csv"))
    zen.set_metadata(rid, draft, build_metadata(prov, summary, companion_doi))
    print("Metadata set")
    result = {"record_id": rid, "concept_id": ids["concept_id"], "doi": doi, "published": False}
    if publish:
        zen.publish(rid)
        result["published"] = True
        print(f"Published {base}/records/{rid}")
    else:
        print(f"Draft ready for review: {base}/uploads/{rid}")
    return result


def main():
    from dotenv import load_dotenv
    load_dotenv()
    ap = argparse.ArgumentParser(description="Upload one archive version to Zenodo")
    ap.add_argument("directory", type=Path)
    ap.add_argument("--concept-id", help="concept ID of the variant's record (default: ZENODO_CONCEPT_ID_<VARIANT>)")
    ap.add_argument("--sandbox", action="store_true",
                    default=os.environ.get("ZENODO_SANDBOX", "").lower() == "true")
    ap.add_argument("--publish", action="store_true", help="publish (default: leave a draft)")
    ap.add_argument("--new-record", action="store_true",
                    help="start a new record (only for the first version of a variant)")
    ap.add_argument("--allow-older", action="store_true", help=argparse.SUPPRESS)  # tests only
    args = ap.parse_args()

    token = os.environ.get("ZENODO_TOKEN")
    if not token:
        sys.exit("Set ZENODO_TOKEN.")
    variant = metadata.read_provenance(args.directory)["variant"].upper()
    # One record per feed variant, never shared
    concept = args.concept_id or os.environ.get(f"ZENODO_CONCEPT_ID_{variant}")
    other = "RAW" if variant == "PROCESSED" else "PROCESSED"
    companion = os.environ.get(f"ZENODO_CONCEPT_DOI_{other}")
    try:
        result = upload_directory(args.directory, SANDBOX if args.sandbox else PRODUCTION, token,
                                  concept, args.publish, companion, args.new_record, args.allow_older)
    except Exception as e:
        sys.exit(f"Upload failed: {e}")
    print(result)
    if not concept:
        print(f"New record: set ZENODO_CONCEPT_ID_{variant}={result['concept_id']} for later versions.")


if __name__ == "__main__":
    main()
