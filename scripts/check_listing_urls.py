#!/usr/bin/env python3
"""Assert catalogue and featured cards use direct Etsy listing URLs."""

from __future__ import annotations

import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LISTING_RE = re.compile(r"^https://www\.etsy\.com/listing/\d+$")
CARD_HREF_RE = re.compile(
    r'<article class="card" data-listing[^>]*>.*?<a href="([^"]+)"',
    re.S,
)
FEATURED_HREF_RE = re.compile(
    r'<div class="card"><span class="tag">(?:Seasonal|Bundle|Workshop|Homestead|Garden)[^"]*</span>'
    r'<h3><a href="([^"]+)"',
)


def card_urls(path: Path) -> list[str]:
    return CARD_HREF_RE.findall(path.read_text(encoding="utf-8"))


def featured_urls(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    if path.name == "index.html":
        start = text.find('<h2 style="margin-top:0">Featured &amp; Seasonal</h2>')
        end = text.find("The shop references")
        if start == -1 or end == -1 or end <= start:
            raise SystemExit("index.html: could not isolate the featured cards")
        text = text[start:end]
    return FEATURED_HREF_RE.findall(text)


def assert_listing_urls(label: str, urls: list[str], expected: int | None = None) -> None:
    if expected is not None and len(urls) != expected:
        raise SystemExit(f"{label}: expected {expected} cards, found {len(urls)}")
    bad = [url for url in urls if not LISTING_RE.match(url)]
    if bad:
        raise SystemExit(f"{label}: {len(bad)} cards are not direct listing URLs, e.g. {bad[0]}")
    print(f"{label}: {len(urls)} direct listing URLs")


def main() -> None:
    catalogue = card_urls(ROOT / "catalogue.html")
    assert_listing_urls("catalogue.html", catalogue, 250)

    category_total = 0
    for path in sorted((ROOT / "catalogue").glob("*.html")):
        if path.name == "index.html":
            urls = card_urls(path)
            assert_listing_urls("catalogue/index.html", urls, 250)
            continue
        urls = card_urls(path)
        assert_listing_urls(str(path.relative_to(ROOT)), urls)
        category_total += len(urls)
    if category_total != 250:
        raise SystemExit(f"category pages: expected 250 cards, found {category_total}")
    print(f"category pages: {category_total} direct listing URLs")

    featured = featured_urls(ROOT / "featured.html")
    home = featured_urls(ROOT / "index.html")
    assert_listing_urls("featured.html", featured)
    assert_listing_urls("index.html featured", home)
    if not featured or featured != home:
        raise SystemExit("featured cards on the home page and featured page do not match")

    # Corrected mappings that the old SKU map got wrong.
    expected = {
        "Maple Syrup Plans Bundle, Sugar Shack Plans, Evaporator Arch, Sap Tank": "https://www.etsy.com/listing/4639817701",
        "Sap Tank Stand Plans, Gravity Feed 55 Gallon Drum Stand and Maple Syrup Finishing": "https://www.etsy.com/listing/4639817173",
        "Chicken Coop and Run Plans, 8x8 Walk-In Coop with 8x12 Covered Run": "https://www.etsy.com/listing/4638965913",
        "10x12 Sugar Shack Plans with Woodshed, Maple Sugarhouse with Steam Cupola": "https://www.etsy.com/listing/4639809394",
        "Chainsaw, Chaps & Mudroom Boot Locker Plans": "https://www.etsy.com/listing/4602609177",
        "8x10 Sugar Shack Plans, Maple Sugarhouse with Steam Cupola": "https://www.etsy.com/listing/4639815947",
        "Folding Chainsaw Sawbuck, Log Hauler Sled & 16-Inch Firewood Measuring Jig Plans": "https://www.etsy.com/listing/4602609029",
    }
    with (ROOT / "data" / "listings.csv").open(newline="", encoding="utf-8") as fh:
        titles = [row["TITLE"] for row in csv.DictReader(fh)]
    with (ROOT / "data" / "sku-listing-urls.csv").open(newline="", encoding="utf-8") as fh:
        mapped = {row["title"]: row["listing_url"] for row in csv.DictReader(fh)}
    html = (ROOT / "catalogue.html").read_text(encoding="utf-8")
    for prefix, url in expected.items():
        title = next((item for item in titles if item.startswith(prefix)), None)
        if not title:
            raise SystemExit(f"missing listing title starting with: {prefix}")
        if mapped.get(title) != url:
            raise SystemExit(f"map mismatch for {prefix}: {mapped.get(title)}")
        if url not in html:
            raise SystemExit(f"catalogue missing corrected URL {url}")
    print("corrected FT-1700, FT-1706, FT-2404, FT-1704, and FT-1705 URLs are present")
    print(f"catalogue cards with direct listing URLs: {len(catalogue)}")
    print(f"featured cards with direct listing URLs: {len(featured)}")


if __name__ == "__main__":
    main()
