# RENTGEN — Official Website

Source for [rentgen.io](https://rentgen.io) — the landing page for **Rentgen**, a local-only API testing tool. No accounts, no cloud, no telemetry.

## Links

- **Live site:** https://rentgen.io
- **Rentgen tool (GitHub):** https://github.com/Rentgen-io/Rentgen
- **Downloads:** https://github.com/Rentgen-io/Rentgen/releases

## What's in this repo

Plain static site — no build step, no framework.

## SEO maintenance

After adding or removing a public HTML page, regenerate the sitemap:

```sh
python3 scripts/generate-sitemap.py
```

Check the complete site before publishing (Python standard library only):

```sh
python3 scripts/check-seo.py
```

The audit checks titles and descriptions for duplicates, canonical and social metadata, one H1 per indexable page, image alt attributes, local links/assets/anchors, document wrapper balance, JSON-LD, incoming internal links, and sitemap freshness. To check only the sitemap without rewriting it:

```sh
python3 scripts/generate-sitemap.py --check
```

Articles use `TechArticle` structured data with the visible headline and Rentgen byline. Keep metadata and structured data synchronized when editing. Do not invent publication dates, ratings, or review counts. Add two relevant reading links when publishing an article, and link it from API Stories so it is discoverable without JavaScript.

The certificate template, update checker, download statistics, and error page intentionally use `noindex`; they stay out of the sitemap and remain crawlable so search engines can read that directive. Existing article filenames are preserved to avoid breaking indexed URLs.

After deployment, submit `https://rentgen.io/sitemap.xml` in Google Search Console and inspect indexing and Core Web Vitals there. The local audit cannot establish search rankings, search traffic, or real-user performance.
