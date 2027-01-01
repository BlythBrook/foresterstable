#!/usr/bin/env python3
"""Rebuild the static catalogue and shared chrome from the committed listing export."""

from __future__ import annotations

import csv
import html
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SHOP = "https://www.etsy.com/shop/TheForestersTable"
SITE = "https://theforesterstable.netlify.app"
LICENCE = "Small-batch selling OK. Plans may not be resold or shared."
AMAZON = "As an Amazon Associate I earn from qualifying purchases."
LISTING_COUNT = 250

BANNED = [
    "Mont" + "essori",
    "Learning" + " Tower",
    "Kitchen" + " Helper",
    "Helper" + " Tower",
    "Helper" + " Stool",
    "Guide" + "craft",
    "Little" + " Partners",
    "IK" + "EA",
    "personal" + " use only",
    "licensed for " + "personal" + " use",
    "commercial " + "license required",
    "personal" + " use",
]

CATEGORIES = [
    ("workshop", "Workshop & shop storage"),
    ("homestead", "Homestead & livestock"),
    ("garden", "Garden, orchard & greenhouse"),
    ("outdoor", "Outdoor structures"),
    ("furniture", "Furniture & home"),
    ("kids", "Kids & family builds"),
    ("woodlot", "Woodlot & firewood planners"),
    ("garden-planners", "Garden planners & logs"),
    ("printables", "Printables, posters & templates"),
    ("bundles", "Bundles"),
]

NAV = """<header><div class="logo">The Forester&rsquo;s <span>Table</span></div>
<nav>
<a href="/">Home</a>
<a href="/catalogue">Catalogue</a>
<a href="/tools">Tools &amp; Hardware</a>
<a href="/pilot-hole-chart">Pilot Holes</a>
<a href="/sanding-grit-guide">Sanding</a>
<a href="/wood-species-guide">Wood Species</a>
<a href="/joinery-guide">Joinery</a>
<a href="/wood-glue-guide">Glue</a>
<a href="/first-year">Start Here</a>
<a href="/free-plan">Free Plan</a>
<a href="/featured">Featured &amp; Seasonal</a>
<a class="shop-link" href="{shop}">Shop on Etsy</a>
</nav></header>""".format(shop=SHOP)

FOOTER = """<footer>The Forester&rsquo;s Table &middot; digital woodworking and homestead plans &middot; Ontario, Canada<br>
<a href="{shop}">Shop all {n} listings on Etsy</a> &middot;
<a href="/catalogue">Catalogue</a> &middot;
<a href="/tools">Tools &amp; Hardware</a> &middot;
<a href="/privacy">Privacy</a><br>
<span class="licence">{licence}</span><br>
<span style="font-size:11px">{amazon} Some links are affiliate links at no cost to you.</span></footer>""".format(
    shop=SHOP, n=LISTING_COUNT, licence=LICENCE, amazon=AMAZON
)

PAGE_CTA = """<div class="box hero-cta"><h2 style="margin-top:0">The full shop is on Etsy</h2>
<p>All {n} current listings are digital downloads. Nothing is shipped.</p>
<a class="cta cta-gold" href="{shop}">Browse the Etsy shop</a>
<a class="cta" href="/catalogue">Open the {n}-listing catalogue</a>
<p class="licence">{licence}</p></div>""".format(
    n=LISTING_COUNT, shop=SHOP, licence=LICENCE
)

# Existing tool pages whose standalone listing is gone. Keep the URL, send people onward.
RETIRED_TOOLS = {
    "ft-1205": "The Springtide Birdhouse Collection is no longer listed on its own. Birdhouse plans are in the gift bundle.",
    "ft-304": "The Fernline Patio Planter is no longer in the current shop catalogue.",
    "ft-803": "The Sentry Garden Cabinet is no longer in the current shop catalogue.",
}

TOOL_SEARCH = {
    "ft-1101": "Chicken Coop Plans 4x6",
    "ft-1102": "8x10 Gable Shed Plans",
    "ft-1103": "Raised Garden Bed Plans",
    "ft-1104": "FT-1104",
    "ft-1202": "FT-1202",
    "ft-1301": "FT-1301",
    "ft-1302": "FT-1302",
    "ft-1303": "FT-1303",
    "ft-1304": "FT-1304",
    "ft-1305": "FT-1305",
    "ft-1501": "FT-1501",
    "ft-1502": "FT-1502",
    "ft-1503": "FT-1503",
    "ft-1504": "FT-1504",
    "ft-1505": "FT-2504",
    "ft-1506": "FT-2505",
    "ft-1507": "FT-1507",
    "ft-1508": "FT-1508",
    "ft-1509": "FT-1509",
    "ft-1510": "French Cleat Wall Plan",
    "ft-1511": "French Cleat Tool Holder",
    "ft-1512": "FT-1512",
    "ft-1601": "FT-1601",
    "ft-1602": "FT-1602",
    "ft-1603": "FT-1603",
    "ft-1604": "FT-1604",
    "ft-1605": "FT-1605",
    "ft-1606": "FT-1606",
    "ft-805": "Compost Bin Plans",
    "ft-907": "FT-907",
    "ft-903": "Acorn Step Stool",
}

TOOL_TITLES = {
    "ft-1504": "Toddler Kitchen Tower",
    "ft-1505": "Front-Facing Toddler Bookshelf",
    "ft-1506": "Toddler Table and Chair",
    "ft-1510": "French Cleat Wall",
    "ft-1511": "French Cleat Tool Holders",
}


def shop_search(query: str) -> str:
    return f"{SHOP}?search_query={quote(query)}"


def clean_text(value: str) -> str:
    text = value or ""
    for word in BANNED:
        text = re.sub(re.escape(word), "", text, flags=re.I)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def usable_sku(raw: str) -> str:
    sku = (raw or "").strip()
    if re.fullmatch(r"FT-[A-Z0-9]+", sku):
        return sku
    return ""


def extract_sku(row: dict) -> str:
    sku = usable_sku(row.get("SKU", ""))
    if sku:
        return sku
    found = re.findall(r"\bFT-[A-Z0-9]+\b", row.get("DESCRIPTION", "") + " " + row.get("TITLE", ""))
    # Prefer a plan number that is not only a bundle contents mention when the title itself has one.
    title_found = re.findall(r"\bFT-[A-Z0-9]+\b", row.get("TITLE", ""))
    if title_found:
        return title_found[0]
    # Use a description SKU only when it appears as the plan's own number near the start.
    head = (row.get("DESCRIPTION") or "")[:280]
    head_found = re.findall(r"\bFT-[A-Z0-9]+\b", head)
    if len(set(head_found)) == 1:
        return head_found[0]
    return ""


def classify(title: str, tags: str, sku: str) -> str:
    blob = f"{title} {sku}".lower()
    if "bundle" in blob or sku.startswith("FT-B"):
        return "bundles"
    if any(k in blob for k in ["woodlot", "firewood lot", "sugarbush planner", "tree planting planner", "windbreak planner", "cruise and stand", "woodlot owner"]):
        return "woodlot"
    if any(k in blob for k in ["garden planner", "seed starting calendar", "harvest log", "crop rotation", "vegetable growing", "garden journal", "garden year", "vegetable garden planner"]):
        return "garden-planners"
    if any(k in blob for k in ["notion", "colouring", "coloring", "activity book", "svg", "curriculum", "mystery", "creativity cards", "poster", "chart poster", "shop poster"]):
        return "printables"
    if any(k in blob for k in ["toddler", "kids ", "child-", "child ", "growth chart", "mud kitchen", "treehouse", "play farm"]):
        return "kids"
    if any(k in blob for k in ["workbench", "work bench", "cleat", "pegboard", "lumber rack", "miter", "crosscut", "jig", "tool cart", "garage", "shop poster", "cut list"]):
        return "workshop"
    if any(k in blob for k in ["chicken", "coop", "brooder", "nest box", "duck", "quail", "pullet", "rabbit", "goat", "sheep", "dog ", "cat tree", "hive", "bee "]):
        return "homestead"
    if any(k in blob for k in ["greenhouse", "raised bed", "planter", "potting", "seed starting", "orchard", "apple crate", "compost", "farm stand", "garden"]):
        return "garden"
    if any(k in blob for k in ["sauna", "shed", "smokehouse", "sugar shack", "sugarhouse", "pergola", "cabin", "barn", "blind", "firewood shed"]):
        return "outdoor"
    return "furniture"


def short_title(title: str) -> str:
    title = clean_text(title)
    if ("Toddler Kitchen Tower" in title or "Kitchen Tower Plans" in title) and "Bundle" not in title:
        return "Toddler Kitchen Tower Plans"
    title = title.split("|")[0].strip()
    if len(title) > 88:
        cut = title[:88].rsplit(" ", 1)[0]
        title = cut.rstrip(",;:") + "…"
    return title


def load_listings() -> list[dict]:
    with (DATA / "listings.csv").open(newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    if len(rows) != LISTING_COUNT:
        raise SystemExit(f"Expected {LISTING_COUNT} listings, found {len(rows)}")

    urls_by_title = {}
    urls_by_id = {}
    with (DATA / "sku-listing-urls.csv").open(newline="", encoding="utf-8") as fh:
        for map_row in csv.DictReader(fh):
            title_key = (map_row.get("title") or "").strip()
            listing_url = (map_row.get("listing_url") or "").strip()
            catalogue_id = (map_row.get("catalogue_id") or "").strip()
            if not listing_url.startswith("https://www.etsy.com/listing/"):
                raise SystemExit(f"Mapped URL is not a direct listing: {listing_url}")
            if title_key:
                if title_key in urls_by_title and urls_by_title[title_key] != listing_url:
                    raise SystemExit(f"Duplicate title in URL map: {title_key}")
                urls_by_title[title_key] = listing_url
            if catalogue_id:
                urls_by_id[catalogue_id] = listing_url

    listings = []
    for index, row in enumerate(rows, start=1):
        raw_sku = (row.get("SKU") or "").strip()
        sku = extract_sku(row)
        title = short_title(row["TITLE"])
        search_title = clean_text(row["TITLE"]).split("|")[0].strip()
        catalogue_id = f"L{index:03d}"
        full_title = (row.get("TITLE") or "").strip()
        price = row["PRICE"].strip()
        try:
            price_fmt = f"CA${float(price):.2f}".replace(".00", "")
            if "." not in price_fmt:
                price_fmt = f"CA${float(price):.2f}"
        except ValueError:
            price_fmt = f"CA${price}"
        # Keep two decimals for money.
        try:
            price_fmt = f"CA${float(price):.2f}"
        except ValueError:
            price_fmt = f"CA${price}"

        # Match by exact full title, then catalogue ID. SKU alone is not unique.
        url = urls_by_title.get(full_title) or urls_by_id.get(catalogue_id) or ""
        if url:
            link_kind = "listing"
        elif sku:
            url = shop_search(sku)
            link_kind = "search-sku"
        else:
            url = shop_search(search_title)
            link_kind = "search-title"

        category = classify(row["TITLE"], row.get("TAGS", ""), sku or raw_sku)
        listings.append(
            {
                "id": catalogue_id,
                "sku": sku,
                "raw_sku": raw_sku,
                "title": title,
                "full_title": clean_text(row["TITLE"]),
                "price": price_fmt,
                "category": category,
                "url": url,
                "link_kind": link_kind,
                "tags": clean_text(row.get("TAGS", "")),
            }
        )
    return listings


def card_html(item: dict) -> str:
    sku = item["sku"] or "Shop listing"
    q = html.escape(f"{item['sku']} {item['full_title']} {item['tags']} {item['category']}")
    return (
        f'<article class="card" data-listing data-cat="{html.escape(item["category"])}" data-q="{q}">'
        f'<span class="tag">{html.escape(sku)}</span>'
        f'<h3><a href="{html.escape(item["url"])}" rel="noopener" target="_blank">{html.escape(item["title"])}</a></h3>'
        f'<p class="price">{html.escape(item["price"])}</p>'
        f'<p class="muted">Digital download. {html.escape(LICENCE)}</p>'
        f'<a href="{html.escape(item["url"])}" rel="noopener" target="_blank">View on Etsy &rarr;</a>'
        f"</article>"
    )


def page_shell(title: str, description: str, canonical: str, body: str, wide: bool = False, extra_js: str = "") -> str:
    main_class = "wide" if wide else ""
    js = f'<script src="{extra_js}"></script>' if extra_js else ""
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(description)}">
<link rel="canonical" href="{html.escape(canonical)}">
<link rel="stylesheet" href="/css/site.css">
</head><body>
{NAV}
<main class="{main_class}">
{PAGE_CTA}
{body}
</main>
{FOOTER}
{js}
</body></html>
"""


def write_catalogue(listings: list[dict]) -> None:
    cat_dir = ROOT / "catalogue"
    cat_dir.mkdir(exist_ok=True)
    options = ['<option value="">All categories</option>']
    cat_links = []
    for slug, label in CATEGORIES:
        options.append(f'<option value="{slug}">{html.escape(label)}</option>')
        cat_links.append(f'<a href="/catalogue/{slug}">{html.escape(label)}</a>')

    cards = "\n".join(card_html(item) for item in listings)
    body = f"""<h1>Plan catalogue</h1>
<p class="sub">{LISTING_COUNT} current Etsy listings, all digital downloads</p>
<p>Search or filter the live shop catalogue. Each card opens that listing on Etsy.</p>
<div class="cat-nav">{''.join(cat_links)}</div>
<div class="filterbar">
<input id="q" type="search" placeholder="Search title, SKU, or tag" aria-label="Search catalogue">
<select id="cat" aria-label="Filter by category">{''.join(options)}</select>
</div>
<p class="muted"><span id="shown-count">{LISTING_COUNT}</span> of {LISTING_COUNT} listings shown</p>
<div class="cards">
{cards}
</div>
"""
    catalogue_page = page_shell(
        "Plan catalogue | The Forester's Table",
        f"Browse all {LISTING_COUNT} digital woodworking, homestead, and planner listings from The Forester's Table.",
        f"{SITE}/catalogue",
        body,
        wide=True,
        extra_js="/js/catalogue.js",
    )
    (ROOT / "catalogue.html").write_text(catalogue_page, encoding="utf-8")
    # Same page at /catalogue/ so a directory URL still shows all 250 listings.
    (cat_dir / "index.html").write_text(catalogue_page, encoding="utf-8")

    by_cat = defaultdict(list)
    for item in listings:
        by_cat[item["category"]].append(item)

    index_cards = []
    for slug, label in CATEGORIES:
        items = by_cat[slug]
        index_cards.append(
            f'<div class="card"><span class="tag">{len(items)} listings</span>'
            f'<h3><a href="/catalogue/{slug}">{html.escape(label)}</a></h3>'
            f'<p>Open this category, or filter the full catalogue.</p>'
            f'<a href="/catalogue/{slug}">View category &rarr;</a></div>'
        )
        cat_body = f"""<h1>{html.escape(label)}</h1>
<p class="sub">{len(items)} listings in this category</p>
<p><a href="/catalogue">&larr; Full catalogue</a></p>
<div class="cards">
{''.join(card_html(item) for item in items)}
</div>
"""
        (cat_dir / f"{slug}.html").write_text(
            page_shell(
                f"{label} | The Forester's Table",
                f"{label} from The Forester's Table. Digital plans and downloads.",
                f"{SITE}/catalogue/{slug}",
                cat_body,
                wide=True,
            ),
            encoding="utf-8",
        )

    (ROOT / "data" / "catalogue.json").write_text(
        json.dumps({"count": len(listings), "listings": listings}, indent=2),
        encoding="utf-8",
    )


def find_listing(listings: list[dict], *needles: str, exclude: tuple[str, ...] = ()) -> dict | None:
    lowered = [n.lower() for n in needles]
    blocked = [n.lower() for n in exclude]
    for item in listings:
        blob = f"{item['sku']} {item['full_title']}".lower()
        if any(n in blob for n in blocked):
            continue
        if all(n in blob for n in lowered):
            return item
    return None


def featured_cards(listings: list[dict]) -> str:
    picks = [
        ("Seasonal · Winter", find_listing(listings, "firewood lot planner"), "Plan the heating-season wood supply: estimate need, track cutting and seasoning, and keep next winter's pile on schedule."),
        ("Seasonal · Planning", find_listing(listings, "vegetable garden planner bundle"), "Garden planners built around the Canadian season. Frost dates are averages, a planning aid rather than a guarantee."),
        ("Bundle", find_listing(listings, "woodlot planner bundle"), "Seven woodlot workbooks for small-woodlot owners, from an Ontario forester. Practical worksheets, not a formal forest management plan."),
        ("Workshop", find_listing(listings, "french cleat wall plan", exclude=("bundle",)), "A modular French cleat wall so shop storage can move when the tools or projects change."),
        ("Workshop", find_listing(listings, "french cleat tool holder", exclude=("bundle",)), "Holders and hangers that hook onto a French cleat wall."),
        ("Workshop", find_listing(listings, "garage storage plans bundle"), "French cleat wall, tool holders, and overhead rack bundled together."),
        ("Homestead", find_listing(listings, "ft-1119"), "A 4-hole roll-away nest box and egg caddy for a cleaner egg collection routine."),
        ("Garden", find_listing(listings, "ft-2602"), "An 8x12 twinwall polycarbonate greenhouse plan with benches and vents."),
    ]
    cards = []
    for tag, item, blurb in picks:
        if not item:
            continue
        cards.append(
            f'<div class="card"><span class="tag">{html.escape(tag)}</span>'
            f'<h3><a href="{html.escape(item["url"])}" rel="noopener" target="_blank">{html.escape(item["title"])}</a></h3>'
            f'<p>{html.escape(blurb)} {html.escape(item["price"])}.</p>'
            f'<a href="{html.escape(item["url"])}" rel="noopener" target="_blank">View on Etsy &rarr;</a></div>'
        )
    return "\n".join(cards)


def write_home_and_featured(listings: list[dict]) -> None:
    cards = featured_cards(listings)
    home_body = f"""<h1>Plans with everything you need and nothing you don&rsquo;t.</h1>
<p class="sub">{LISTING_COUNT} digital woodworking, homestead, and planner listings</p>
<p>The Forester&rsquo;s Table publishes step-by-step woodworking plans, homestead builds, and the reference charts that live on a good shop wall.
Free versions of the most-used references are below. The full catalogue lives on Etsy, and every listing is a digital download.</p>
<div class="box"><h2 style="margin-top:0">Free plan: The Acorn Step Stool</h2>
<p>The month-one project from the First Year path: full cut list, drawings, and steps. Free download, no email required.</p>
<a class="cta" href="/free-plan">Get the free plan</a></div>
<div class="box"><h2 style="margin-top:0">Workshop Tools &amp; Hardware Checklists</h2>
<p>Stocking up for a weekend build? Use the brand-neutral hardware and consumable checklists for French cleat garage storage, homestead and orchard builds, and the 8-tool beginner bench.</p>
<div class="cards">
<div class="card"><span class="tag">Shop Storage</span><h3><a href="/tools#french-cleat">French Cleat &amp; Garage Hardware</a></h3><p>Structural lag screws, #8 self-tapping wood screws, Titebond III waterproof glue, tapered countersink bits, and pocket-hole jigs.</p><a href="/tools#french-cleat">Open checklist &rarr;</a></div>
<div class="card"><span class="tag">Homestead &amp; Outdoor</span><h3><a href="/tools#homestead-orchard">Smokehouse, Coop &amp; Orchard Hardware</a></h3><p>304/316 stainless deck screws, heavy T-hinges, smokehouse thermometers, nylon cider pressing bags, and food-grade finishes.</p><a href="/tools#homestead-orchard">Open checklist &rarr;</a></div>
<div class="card"><span class="tag">Starter Bench</span><h3><a href="/tools#starter-kit">The Core 8-Tool Starter Kit</a></h3><p>The eight tools that build the First Year project path without wasted bench clutter.</p><a href="/tools#starter-kit">Open checklist &rarr;</a></div>
</div>
<p style="margin-bottom:6px"><strong>Quick shop staples on Amazon:</strong>
<a href="https://www.amazon.com/s?k=Titebond+III+Ultimate+Wood+Glue&tag=theforesterst-20" rel="sponsored nofollow noopener" target="_blank">Titebond III waterproof glue</a> &middot;
<a href="https://www.amazon.com/s?k=countersink+drill+bit+set+woodworking+%238&tag=theforesterst-20" rel="sponsored nofollow noopener" target="_blank">#8 countersink bit set</a> &middot;
<a href="https://www.amazon.com/s?k=18v+cordless+drill+driver+combo+kit&tag=theforesterst-20" rel="sponsored nofollow noopener" target="_blank">cordless drill/driver combo</a> &middot;
<a href="https://www.amazon.com/s?k=5+inch+random+orbit+sander&tag=theforesterst-20" rel="sponsored nofollow noopener" target="_blank">5&Prime; random-orbit sander</a> &middot;
<a href="https://www.amazon.com/s?k=woodworking+project+plans+book+beginner&tag=theforesterst-20" rel="sponsored nofollow noopener" target="_blank">beginner woodworking books</a></p>
<p class="disclosure">{AMAZON} Affiliate links may earn a commission at no extra cost to you.</p>
<a class="cta" href="/tools">Browse all tool &amp; hardware checklists</a></div>
<div class="box"><h2 style="margin-top:0">Featured &amp; Seasonal</h2>
<div class="cards">
{cards}
</div>
<a class="cta" href="/featured">See all featured &amp; seasonal plans</a></div>
<h2>The shop references</h2>
<p><a href="/tools">Tools &amp; hardware checklists</a> &middot;
<a href="/pilot-hole-chart">Pilot hole &amp; screw size chart</a> &middot;
<a href="/sanding-grit-guide">Sanding grit guide</a> &middot;
<a href="/wood-species-guide">Wood species selector</a> &middot;
<a href="/joinery-guide">Joinery selector</a> &middot;
<a href="/wood-glue-guide">Wood glue chart</a></p>
<h2>New to woodworking?</h2>
<p><a href="/first-year">Start here: the 12-month learning path</a>. Twelve projects, each teaching the skills the next one needs, starting with about $300 of tools.</p>
"""
    (ROOT / "index.html").write_text(
        page_shell(
            "Woodworking plans, guides & shop references | The Forester's Table",
            f"{LISTING_COUNT} digital woodworking plans, homestead builds, guides, and shop references from The Forester's Table.",
            f"{SITE}/",
            home_body,
        ),
        encoding="utf-8",
    )

    featured_body = f"""<h1>Featured &amp; Seasonal</h1>
<p class="sub">What is timely right now, plus popular shop builds</p>
<p>Seasonal planners for heating with wood and getting ready for next year&rsquo;s garden, woodlot workbooks, and the storage plans that tidy a shop or garage. Each card opens the current Etsy listing or a shop search for that plan.</p>
<div class="cards">
{cards}
</div>
<div class="box">
<h2 style="margin-top:0">Curated Tools &amp; Hardware for Our Featured Builds</h2>
<p>Building a French cleat wall, organizing garage lumber, or seasoning next winter&rsquo;s firewood? Grab the hardware before you start cutting:</p>
<ul>
<li><strong>French Cleat &amp; Garage Wall Hardware:</strong> <a href="https://www.amazon.com/s?k=1%2F4+x+3-1%2F2+structural+lag+screws+washer+head&tag=theforesterst-20" rel="sponsored nofollow noopener" target="_blank">1/4&Prime; &times; 3-1/2&Prime; structural lag screws</a> for studs, <a href="https://www.amazon.com/s?k=number+8+x+1-1%2F4+wood+screws+self+tapping&tag=theforesterst-20" rel="sponsored nofollow noopener" target="_blank">#8 &times; 1-1/4&Prime; cabinet screws</a>, <a href="https://www.amazon.com/s?k=Titebond+III+Ultimate+Wood+Glue&tag=theforesterst-20" rel="sponsored nofollow noopener" target="_blank">Titebond III waterproof wood glue</a>, <a href="https://www.amazon.com/s?k=tapered+countersink+drill+bit+set+%238&tag=theforesterst-20" rel="sponsored nofollow noopener" target="_blank">tapered #8 countersink bits</a>, and a <a href="https://www.amazon.com/s?k=stud+finder+wall+scanner+magnetic&tag=theforesterst-20" rel="sponsored nofollow noopener" target="_blank">stud finder</a>.</li>
<li><strong>Firewood &amp; Woodlot Gear:</strong> <a href="https://www.amazon.com/s?k=digital+firewood+moisture+meter+pin&tag=theforesterst-20" rel="sponsored nofollow noopener" target="_blank">Digital firewood moisture meter</a>, <a href="https://www.amazon.com/s?k=forestry+loggers+diameter+tape+50+ft&tag=theforesterst-20" rel="sponsored nofollow noopener" target="_blank">forestry logger&rsquo;s diameter tape</a>, and a <a href="https://www.amazon.com/s?k=Fiskars+X27+splitting+axe+maul&tag=theforesterst-20" rel="sponsored nofollow noopener" target="_blank">heavy splitting axe</a>.</li>
<li><strong>Homestead &amp; Outdoor Builds:</strong> <a href="https://www.amazon.com/s?k=304+stainless+steel+deck+screws+%238+%2310&tag=theforesterst-20" rel="sponsored nofollow noopener" target="_blank">304 stainless steel deck screws</a>, <a href="https://www.amazon.com/s?k=heavy+duty+black+T+hinges+gate+latch&tag=theforesterst-20" rel="sponsored nofollow noopener" target="_blank">heavy-duty T-hinges</a>, and <a href="https://www.amazon.com/s?k=nylon+mesh+cider+press+filter+bags&tag=theforesterst-20" rel="sponsored nofollow noopener" target="_blank">nylon cider pressing bags</a>.</li>
</ul>
<p class="disclosure">{AMAZON} Affiliate links may earn a commission at no extra cost to you.</p>
<a class="cta" href="/tools">Open the Complete Workshop Hardware Checklists &rarr;</a>
</div>
"""
    (ROOT / "featured.html").write_text(
        page_shell(
            "Featured & Seasonal Plans | The Forester's Table",
            "Featured digital plans and planners: firewood, garden, woodlot, and shop storage.",
            f"{SITE}/featured",
            featured_body,
        ),
        encoding="utf-8",
    )


def replace_chrome(html_text: str) -> str:
    html_text = re.sub(r"<header>.*?</header>", NAV, html_text, count=1, flags=re.S)
    html_text = re.sub(r"<footer>.*?</footer>", FOOTER, html_text, count=1, flags=re.S)
    html_text = html_text.replace("https://theforesterstable.etsy.com", SHOP)
    html_text = html_text.replace("Shop all 90 plans on Etsy", f"Shop all {LISTING_COUNT} listings on Etsy")
    html_text = html_text.replace("90+ heirloom woodworking plans, guides, and shop tools", f"{LISTING_COUNT} digital woodworking plans, guides, and shop tools")
    html_text = html_text.replace("As an Amazon Associate we earn from qualifying purchases.", AMAZON)
    old_licence = "Licensed for " + "personal" + " use"
    html_text = html_text.replace(old_licence + " &mdash; build as many as you like for yourself and friends.", LICENCE)
    html_text = html_text.replace(old_licence + " — build as many as you like for yourself and friends.", LICENCE)
    html_text = html_text.replace("working Ontario forester", "an Ontario forester")
    html_text = html_text.replace("The StepUp Toddler Kitchen Tower", "Toddler Kitchen Tower")
    html_text = html_text.replace("StepUp Toddler Kitchen Tower", "Toddler Kitchen Tower")
    if 'href="/css/site.css"' not in html_text and "<style>" in html_text:
        html_text = html_text.replace("</head>", '<link rel="stylesheet" href="/css/site.css">\n</head>', 1)
    if PAGE_CTA not in html_text and "<main" in html_text:
        html_text = re.sub(r"(<main[^>]*>)", r"\1" + PAGE_CTA, html_text, count=1)
    return html_text


def update_existing_pages(listings: list[dict]) -> None:
    skip = {
        ROOT / "googlef2b315d3640bfa59.html",
        ROOT / "index.html",
        ROOT / "featured.html",
        ROOT / "catalogue.html",
    }
    for path in sorted(ROOT.rglob("*.html")):
        if path in skip or "catalogue" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        if path.name == "privacy.html":
            text = rewrite_privacy(text)
        else:
            text = replace_chrome(text)
        if path.parent.name == "tools" and path.name != "index.html":
            text = update_tool_page(path, text, listings)
        if path.name in {"tools.html", "index.html"} and path.parent.name == "tools":
            text = update_tools_index(text)
        if path.name == "tools.html":
            text = update_tools_index(text)
        if path.name == "free-plan.html":
            text = text.replace(
                "The full catalog &mdash; garage storage, workshop furniture, kids&rsquo; builds and more &mdash; is in the",
                f"The full catalogue of {LISTING_COUNT} digital listings is in the",
            )
            if LICENCE not in text:
                text = text.replace(
                    'download>Download the free plan (PDF)</a>',
                    f'download>Download the free plan (PDF)</a>\n<p class="disclosure">{LICENCE}</p>',
                )
        if path.name == "first-year.html":
            guide = find_listing(listings, "first year")
            href = guide["url"] if guide else shop_search("FT-G01")
            text = re.sub(
                r'<a class="cta" href="[^"]+">Get the full guide with all 12 plans \((?:\$|CA\$)9\.99\)</a>',
                f'<a class="cta" href="{href}">Get the full guide with all 12 plans (CA$9.99)</a>',
                text,
            )
        path.write_text(text, encoding="utf-8")


def rewrite_privacy(text: str) -> str:
    # Keep the existing policy substance and company contact. Add the shared chrome.
    inner = re.search(r"<body>(.*)</body>", text, flags=re.S)
    body = inner.group(1).strip() if inner else text
    policy = re.search(r"(<h1>.*?Privacy Policy</h1>.*?)(?:</main>|<footer>|$)", body, flags=re.S)
    if policy:
        body = policy.group(1).strip()
    body = body.replace("The Foresters Table", "The Forester&rsquo;s Table")
    return page_shell(
        "Privacy Policy | The Forester's Table",
        "Privacy policy for The Forester's Table digital plan shop.",
        f"{SITE}/privacy",
        body,
    )


def update_tools_index(text: str) -> str:
    text = text.replace("Plan-by-Plan Tool &amp; Material Lists (34 Plans)", "Plan-by-Plan Tool &amp; Material Lists")
    text = text.replace("The StepUp Toddler Kitchen Tower", "Toddler Kitchen Tower")
    text = text.replace("The Little Library Bookshelf", "Front-Facing Toddler Bookshelf")
    text = text.replace("The Sprout Table &amp; Chair", "Toddler Table and Chair")
    text = text.replace("The Holdfast Cleat Wall", "French Cleat Wall")
    text = text.replace("The Holdfast Tool Holders", "French Cleat Tool Holders")
    # Drop cards for retired standalone plans; the URLs still resolve.
    for sku in ("ft-1205", "ft-304", "ft-803"):
        text = re.sub(
            rf'<div class="card"><span class="tag">FT-{sku[3:].upper()}</span>.*?</div>',
            "",
            text,
            flags=re.S,
        )
        # tags in source are like FT-1205
    text = re.sub(
        r'<div class="card"><span class="tag">FT-1205</span>.*?</div>',
        "",
        text,
        flags=re.S,
    )
    text = re.sub(
        r'<div class="card"><span class="tag">FT-304</span>.*?</div>',
        "",
        text,
        flags=re.S,
    )
    text = re.sub(
        r'<div class="card"><span class="tag">FT-803</span>.*?</div>',
        "",
        text,
        flags=re.S,
    )
    return text


def update_tool_page(path: Path, text: str, listings: list[dict]) -> str:
    slug = path.stem
    if slug in RETIRED_TOOLS:
        note = RETIRED_TOOLS[slug]
        body = f"""<h1>Plan checklist moved</h1>
<p>{html.escape(note)}</p>
<p>The checklist URL still works so old links do not break. Use the catalogue or the Etsy shop for current plans.</p>
<a class="cta" href="/catalogue">Open the catalogue</a>
<a class="cta" href="/tools">Back to tool lists</a>
"""
        return page_shell(
            f"Checklist update | The Forester's Table",
            note,
            f"{SITE}/tools/{slug}",
            body,
        )
    query = TOOL_SEARCH.get(slug)
    if query:
        item = find_listing(listings, query.lower())
        href = item["url"] if item else shop_search(query)
        label = TOOL_TITLES.get(slug)
        if label:
            text = re.sub(r"(<p class=\"sub\">FT-[0-9]+ ).*?(</p>)", rf"\1{html.escape(label)}\2", text, count=1)
            text = text.replace(f"Tools for {slug.upper().replace('FT-', 'FT-')}", f"Tools for {slug.upper()}")
        cta = f'<a class="cta cta-gold" href="{html.escape(href)}" rel="noopener" target="_blank">View this plan on Etsy</a>'
        if "View this plan on Etsy" in text:
            text = re.sub(
                r'<a class="cta cta-gold" href="[^"]+" rel="noopener" target="_blank">View this plan on Etsy</a>',
                cta,
                text,
                count=1,
            )
        else:
            text = text.replace('<a class="cta" href="/tools">All Workshop Hardware Checklists</a>', cta + ' <a class="cta" href="/tools">All Workshop Hardware Checklists</a>')
    if slug == "ft-903":
        text = text.replace(
            "Browse plans on Etsy",
            "Browse plans on Etsy",
        )
        if "/free-plan" not in text:
            text = text.replace(
                '<a class="cta" href="/tools">All Workshop Hardware Checklists</a>',
                '<a class="cta" href="/free-plan">Download the free plan</a> <a class="cta" href="/tools">All Workshop Hardware Checklists</a>',
            )
    return text


def write_sitemap() -> None:
    urls = [
        "/",
        "/catalogue",
        "/featured",
        "/first-year",
        "/free-plan",
        "/joinery-guide",
        "/pilot-hole-chart",
        "/sanding-grit-guide",
        "/wood-glue-guide",
        "/wood-species-guide",
        "/privacy",
        "/tools",
    ]
    for slug, _ in CATEGORIES:
        urls.append(f"/catalogue/{slug}")
    for path in sorted((ROOT / "tools").glob("ft-*.html")):
        urls.append(f"/tools/{path.stem}")
    lines = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for url in urls:
        loc = SITE + ("" if url == "/" else url)
        if url == "/":
            loc = SITE + "/"
        lines.append(f"  <url><loc>{loc}</loc></url>")
    lines.append("</urlset>")
    (ROOT / "sitemap.xml").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_readme() -> None:
    (ROOT / "README.md").write_text(
        """# The Forester's Table

Static companion site for the Etsy shop. No build step is required to host the HTML.

## Refresh the catalogue

```bash
python3 scripts/build_site.py
```

The script reads `data/listings.csv` and the title-keyed map in `data/sku-listing-urls.csv`, then writes `catalogue.html`, category pages, the homepage featured cards, and `sitemap.xml`.

Listing URLs are matched by exact full title or catalogue ID. SKU alone is not used, because some SKUs are blank or shared. If a later listing is missing from the map, the card falls back to an Etsy shop search.
""",
        encoding="utf-8",
    )


def main() -> None:
    listings = load_listings()
    write_catalogue(listings)
    write_home_and_featured(listings)
    update_existing_pages(listings)
    write_sitemap()
    write_readme()
    kinds = Counter(item["link_kind"] for item in listings)
    print(f"Built catalogue with {len(listings)} listings: {dict(kinds)}")
    print("Categories:", dict(Counter(item["category"] for item in listings)))


if __name__ == "__main__":
    main()
