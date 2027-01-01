# The Forester's Table

Static companion site for the Etsy shop. No build step is required to host the HTML.

## Refresh the catalogue

```bash
python3 scripts/build_site.py
```

The script reads `data/listings.csv` and `data/sku-listing-urls.csv`, then writes `catalogue.html`, category pages, the homepage featured cards, and `sitemap.xml`.

Listing URLs come only from the SKU map. If a SKU has no mapped URL, the card links to the Etsy shop search for that SKU.
