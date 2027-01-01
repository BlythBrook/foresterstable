# The Forester's Table

Static companion site for the Etsy shop. No build step is required to host the HTML.

## Refresh the catalogue

```bash
python3 scripts/build_site.py
```

The script reads `data/listings.csv` and the title-keyed map in `data/sku-listing-urls.csv`, then writes `catalogue.html`, category pages, the homepage featured cards, and `sitemap.xml`.

Listing URLs are matched by exact full title or catalogue ID. SKU alone is not used, because some SKUs are blank or shared. If a later listing is missing from the map, the card falls back to an Etsy shop search.
