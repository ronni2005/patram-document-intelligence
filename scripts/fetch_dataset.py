"""Download the source PDFs listed in data/dataset_spec.json.

The PDFs are not in Git: no publisher grants redistribution in writing, so each person runs
this once to rebuild the collection locally. Files already present are left alone unless
--force is given, and a file whose SHA-256 does not match data/manifest.json is reported.

    python scripts/fetch_dataset.py            # fetch what is missing, then verify
    python scripts/fetch_dataset.py --verify   # verify only, download nothing

Only plain GET requests are made to the official URLs in the spec. If a publisher answers
with a bot challenge instead of the file, that is reported and the file is skipped; nothing
here tries to work around an access control.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

SPEC_PATH = Path("data/dataset_spec.json")
MANIFEST_PATH = Path("data/manifest.json")
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
TIMEOUT_SECONDS = 600


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def expected_hashes(manifest_path: Path = MANIFEST_PATH) -> dict[str, str]:
    """document_id -> sha256, for documents the manifest has measured."""
    if not manifest_path.is_file():
        return {}
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    return {d["document_id"]: d["sha256"] for d in manifest["documents"] if d.get("sha256")}


def download(url: str, destination: Path) -> tuple[bool, str]:
    """Fetch url to destination. Returns (ok, message). A non-PDF reply is not saved."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT,
                                                   "Accept": "application/pdf,*/*"})
    partial = destination.with_suffix(destination.suffix + ".part")
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            content_type = response.headers.get("Content-Type", "")
            with open(partial, "wb") as handle:
                while chunk := response.read(1 << 20):
                    handle.write(chunk)
    except (urllib.error.URLError, OSError) as e:
        partial.unlink(missing_ok=True)
        return False, f"request failed: {e}"

    with open(partial, "rb") as handle:
        header = handle.read(5)
    if header != b"%PDF-":
        size = partial.stat().st_size
        partial.unlink()
        return False, (f"server did not return a PDF (Content-Type {content_type!r}, "
                       f"{size} bytes). This is usually a bot-protection page; fetch the "
                       f"file manually in a browser and save it to {destination}.")
    partial.replace(destination)
    return True, f"{destination.stat().st_size} bytes"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--spec", default=str(SPEC_PATH))
    parser.add_argument("--manifest", default=str(MANIFEST_PATH))
    parser.add_argument("--force", action="store_true", help="re-download files already present")
    parser.add_argument("--verify", action="store_true", help="check hashes, download nothing")
    parser.add_argument("--only", action="append", help="limit to this document_id (repeatable)")
    args = parser.parse_args(argv)

    spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    known = expected_hashes(Path(args.manifest))
    failures = 0

    for document in spec["documents"]:
        document_id = document["document_id"]
        if args.only and document_id not in args.only:
            continue
        destination = Path(document["local_path"])
        print(f"{document_id}")

        if destination.is_file() and not args.force:
            print(f"  present: {destination}")
        elif args.verify:
            print(f"  MISSING: {destination}")
            failures += 1
            continue
        else:
            print(f"  fetching {document['source_url']}")
            ok, message = download(document["source_url"], destination)
            print(f"  {'saved' if ok else 'FAILED'}: {message}")
            if not ok:
                failures += 1
                continue

        expected = known.get(document_id)
        if not expected:
            print("  hash: not in the manifest yet, nothing to compare")
        else:
            actual = sha256_of(destination)
            if actual == expected:
                print(f"  hash ok: {actual[:16]}...")
            else:
                print(f"  HASH MISMATCH\n    expected {expected}\n    actual   {actual}")
                failures += 1

    for excluded in spec.get("excluded_candidates", []):
        print(f"{excluded['document_id']}: excluded -- {excluded['reason']}")

    if failures:
        print(f"\n{failures} problem(s). Rerun src/build_manifest.py after fixing them.")
    else:
        print("\nall listed documents present and matching the manifest.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
