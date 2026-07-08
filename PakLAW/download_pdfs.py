"""Download all PDFs from pakistancode.gov.pk/pdffiles/ into this folder."""
from __future__ import annotations

import re
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

BASE_URL = "https://pakistancode.gov.pk/pdffiles/"
INDEX_URL = BASE_URL
OUT_DIR = Path(__file__).resolve().parent
INDEX_CACHE = OUT_DIR / "_pdffiles_index.html"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
WORKERS = 6
RETRIES = 3
TIMEOUT = 120


def fetch_index() -> str:
    req = urllib.request.Request(INDEX_URL, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read().decode("utf-8", errors="replace")


def parse_pdf_hrefs(html: str) -> list[str]:
    # Apache directory listing: href="filename.pdf"
    names = re.findall(r'href="([^"]+\.pdf)"', html, flags=re.IGNORECASE)
    seen: set[str] = set()
    ordered: list[str] = []
    for name in names:
        if name in seen:
            continue
        seen.add(name)
        ordered.append(name)
    return ordered


def download_one(href: str) -> tuple[str, str]:
    """Returns (href, status) where status is ok|skip|fail."""
    # href may be URL-encoded in the listing (e.g. %20, %2520)
    decoded_name = urllib.parse.unquote(href)
    dest = OUT_DIR / decoded_name
    if dest.exists() and dest.stat().st_size > 500:
        return href, "skip"

    url = BASE_URL + urllib.parse.quote(decoded_name, safe="/()")
    last_err: Exception | None = None
    for attempt in range(1, RETRIES + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                data = resp.read()
            if len(data) < 100:
                last_err = ValueError(f"tiny file ({len(data)} bytes)")
                time.sleep(attempt)
                continue
            dest.write_bytes(data)
            return href, "ok"
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            time.sleep(attempt * 2)
    return href, f"fail: {last_err}"


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if INDEX_CACHE.exists():
        html = INDEX_CACHE.read_text(encoding="utf-8", errors="replace")
    else:
        print("Fetching directory index...")
        html = fetch_index()
        INDEX_CACHE.write_text(html, encoding="utf-8")

    hrefs = parse_pdf_hrefs(html)
    print(f"Found {len(hrefs)} PDFs -> {OUT_DIR}")

    ok = skip = fail = 0
    failures: list[str] = []
    log_path = OUT_DIR / "_download_failures.log"

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futures = {pool.submit(download_one, h): h for h in hrefs}
        done = 0
        total = len(futures)
        for fut in as_completed(futures):
            href, status = fut.result()
            done += 1
            if status == "ok":
                ok += 1
            elif status == "skip":
                skip += 1
            else:
                fail += 1
                failures.append(f"{href}\t{status}")
            if done % 50 == 0 or done == total:
                print(f"Progress {done}/{total}  ok={ok} skip={skip} fail={fail}", flush=True)

    if failures:
        log_path.write_text("\n".join(failures) + "\n", encoding="utf-8")
        print(f"Failures logged to {log_path}")
    print(f"Done. ok={ok} skip={skip} fail={fail}")
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
