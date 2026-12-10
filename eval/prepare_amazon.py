"""Download a bounded raw prefix from the pinned Amazon Reviews 2023 release."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import tempfile

import httpx

from src.intelligence.ingestion import AMAZON_BASE, AMAZON_REVISION


def fetch_prefix(category, output, rows, max_bytes=64 * 1024 * 1024):
    if not re.fullmatch(r"[A-Za-z_]+", category) or not 1 <= rows <= 10000:
        raise ValueError("Use a dataset category and a prefix between 1 and 10,000 rows")
    url = f"{AMAZON_BASE}/{category}.jsonl"
    downloaded = written = 0
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=output.parent, delete=False) as file:
        temporary = Path(file.name)
    try:
        with temporary.open("wb") as file:
            with httpx.stream("GET", url, follow_redirects=True, timeout=25) as response:
                response.raise_for_status()
                if response.url.scheme != "https":
                    raise ValueError("Dataset redirects must use HTTPS")
                pending = bytearray()
                for chunk in response.iter_bytes(chunk_size=65536):
                    downloaded += len(chunk)
                    if downloaded > max_bytes:
                        raise ValueError("Source exceeded the bounded download budget")
                    pending.extend(chunk)
                    lines = pending.split(b"\n")
                    pending = lines.pop()
                    for line in lines:
                        if written == rows:
                            break
                        json.loads(line)
                        file.write(line + b"\n")
                        written += 1
                    if written == rows:
                        break
                if pending and written < rows:
                    json.loads(pending)
                    file.write(pending + b"\n")
                    written += 1
        if not written:
            raise ValueError("The source returned no JSONL records")
        checksum = hashlib.sha256(temporary.read_bytes()).hexdigest()
        temporary.replace(output)
    finally:
        temporary.unlink(missing_ok=True)
    return {"source_url": url, "revision": AMAZON_REVISION, "rows": written, "sha256": checksum,
            "sample": "raw prefix with original line numbers, not representative"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--category", default="Digital_Music")
    parser.add_argument("--rows", type=int, default=2000)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    result = fetch_prefix(args.category, args.output, args.rows)
    manifest = args.output.with_suffix(args.output.suffix + ".manifest.json")
    manifest.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
