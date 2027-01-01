#!/usr/bin/env python3
"""Check internal links in the static site."""

from __future__ import annotations

import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parents[1]


class LinkParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.hrefs: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        href = dict(attrs).get("href")
        if href:
            self.hrefs.append(href)


def resolve(href: str) -> Path | None:
    parsed = urlparse(href)
    if parsed.scheme in {"http", "https", "mailto"}:
        return None
    path = unquote(parsed.path)
    if not path or path == "/":
        return ROOT / "index.html"
    rel = path.lstrip("/")
    candidates = [
        ROOT / rel,
        ROOT / f"{rel}.html",
        ROOT / rel / "index.html",
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return candidates[0]


def main() -> None:
    missing = []
    checked = 0
    pages = 0
    for page in sorted(ROOT.rglob("*.html")):
        if ".git" in page.parts:
            continue
        pages += 1
        parser = LinkParser()
        parser.feed(page.read_text(encoding="utf-8"))
        for href in parser.hrefs:
            target = resolve(href)
            if target is None:
                continue
            checked += 1
            if not target.exists():
                missing.append(f"{page.relative_to(ROOT)} -> {href}")
    print(f"pages {pages}")
    print(f"internal links checked {checked}")
    print(f"broken {len(missing)}")
    for item in missing:
        print(item)
    if missing:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
