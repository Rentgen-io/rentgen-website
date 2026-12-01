#!/usr/bin/env python3
"""Audit static pages, metadata, structured data, crawl paths, and the sitemap."""
from collections import Counter, defaultdict
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit
import json
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
ORIGIN = 'https://rentgen.io'


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.metadata = defaultdict(list)
        self.canonicals = []
        self.references = []
        self.links = []
        self.images = []
        self.ids = []
        self.h1s = 0
        self.lang = None
        self.title = ''
        self.titles = 0
        self.in_title = False
        self.wrappers = Counter()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in ('html', 'head', 'body', 'main', 'article'):
            self.wrappers[tag] += 1
        if tag == 'html':
            self.lang = attrs.get('lang')
        if tag == 'title':
            self.titles += 1
            self.in_title = True
        if tag == 'h1':
            self.h1s += 1
        if tag == 'meta':
            self.metadata[attrs.get('name', attrs.get('property'))].append(attrs.get('content', ''))
        if tag == 'link' and attrs.get('rel') == 'canonical':
            self.canonicals.append(attrs.get('href'))
        if tag == 'img':
            self.images.append(attrs)
        if tag == 'a':
            self.links.append(attrs.get('href', ''))
        for attribute in ('href', 'src', 'poster', 'data-demo-src'):
            if attrs.get(attribute):
                self.references.append(attrs[attribute])
        if 'id' in attrs:
            self.ids.append(attrs['id'])

    def handle_endtag(self, tag):
        if tag in ('html', 'head', 'body', 'main', 'article'):
            self.wrappers[tag] -= 1
        if tag == 'title':
            self.in_title = False

    def handle_data(self, data):
        if self.in_title:
            self.title += data

    @property
    def noindex(self):
        return 'noindex' in ','.join(self.metadata.get('robots', [])).lower()


def main():
    pages = {}
    sources = {}
    errors = []
    incoming = Counter()
    titles = defaultdict(list)
    descriptions = defaultdict(list)
    for path in sorted(ROOT.rglob('*.html')):
        if any(part.startswith('.') for part in path.relative_to(ROOT).parts):
            continue
        source = path.read_text(encoding='utf-8')
        page = Page()
        page.feed(source)
        pages[path] = page
        sources[path] = source

    def fail(path, message):
        errors.append(f'{path.relative_to(ROOT)}: {message}')

    def local_target(path, href):
        url = urlsplit(href)
        if url.netloc and url.netloc != 'rentgen.io':
            return None
        if url.scheme and url.scheme not in ('http', 'https'):
            return None
        target = ((ROOT / unquote(url.path).lstrip('/')) if url.netloc or url.path.startswith('/')
                  else (path.parent / unquote(url.path)) if url.path else path)
        if target.is_dir():
            target /= 'index.html'
        return target.resolve()

    for path, page in pages.items():
        if any(page.wrappers.values()):
            fail(path, f'Unbalanced document wrappers: {dict(page.wrappers)}')
        if len(page.ids) != len(set(page.ids)):
            fail(path, 'Duplicate HTML IDs')
        for href in page.references:
            target = local_target(path, href)
            if target is None:
                continue
            if not target.exists():
                fail(path, f'Broken local reference: {href}')
            fragment = unquote(urlsplit(href).fragment)
            if target in pages and fragment and fragment not in pages[target].ids:
                fail(path, f'Missing anchor: {href}')
        for href in page.links:
            target = local_target(path, href)
            if target in pages and target != path and not page.noindex:
                incoming[target] += 1
        if page.noindex:
            continue
        if page.lang != 'en' or page.titles != 1 or not page.title.strip() or page.h1s != 1:
            fail(path, 'Expected lang=en, one nonempty title, and one H1')
        if len(page.canonicals) != 1:
            fail(path, 'Expected exactly one canonical')
            continue
        canonical = page.canonicals[0]
        url = urlsplit(canonical)
        if not canonical.startswith(ORIGIN + '/') or url.query or url.fragment or local_target(path, canonical) != path:
            fail(path, f'Invalid self canonical: {canonical}')
        for name in ('viewport', 'description', 'og:title', 'og:description', 'og:url', 'og:type',
                     'og:image', 'twitter:card', 'twitter:title', 'twitter:description', 'twitter:image'):
            values = page.metadata.get(name, [])
            if len(values) != 1 or not values[0].strip():
                fail(path, f'Missing, empty or duplicate metadata: {name}')
        if page.metadata.get('og:url') != [canonical]:
            fail(path, 'og:url does not match canonical')
        title = ' '.join(page.title.split())
        if page.metadata.get('og:title') != [title] or page.metadata.get('twitter:title') != [title]:
            fail(path, 'Social titles do not match the page title')
        if page.metadata.get('og:description') != page.metadata.get('description') or page.metadata.get('twitter:description') != page.metadata.get('description'):
            fail(path, 'Social descriptions do not match the page description')
        if any('alt' not in image for image in page.images):
            fail(path, 'Image missing alt attribute')
        titles[' '.join(page.title.split())].append(path)
        descriptions[page.metadata.get('description', [''])[0]].append(path)
        blocks = re.findall(r'<script\b[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', sources[path], re.S)
        if not blocks:
            fail(path, 'Missing structured data')
        for block in blocks:
            try:
                data = json.loads(block)
                for node in data.get('@graph', [data]):
                    if node.get('@type') == 'TechArticle':
                        if node.get('url') != canonical or not node.get('headline') or not node.get('author'):
                            fail(path, 'Incomplete article structured data')
                        if node.get('description') not in page.metadata.get('description', []):
                            fail(path, 'Article description does not match metadata')
            except (ValueError, TypeError) as error:
                fail(path, f'Invalid JSON-LD: {error}')
    for label, values in [('title', titles), ('description', descriptions)]:
        for value, paths in values.items():
            if len(paths) > 1:
                errors.append(f'Duplicate {label}: {value}')
    for path, page in pages.items():
        if not page.noindex and path != ROOT / 'index.html' and not incoming[path]:
            fail(path, 'No incoming crawlable internal link')
    robots = (ROOT / 'robots.txt').read_text(encoding='utf-8')
    if f'Sitemap: {ORIGIN}/sitemap.xml' not in robots:
        errors.append('robots.txt: Missing sitemap directive')
    result = subprocess.run([sys.executable, str(ROOT / 'scripts/generate-sitemap.py'), '--check'],
                            capture_output=True, text=True)
    if result.returncode:
        errors.append(result.stderr.strip() or result.stdout.strip())
    if errors:
        print('\n'.join(errors))
        raise SystemExit(1)
    print(f'PASS: {len(pages)} pages audited; {sum(not p.noindex for p in pages.values())} indexable.')
    print('Metadata, H1s, canonical URLs, local links/assets/anchors, image alt text, JSON-LD, crawl paths and sitemap passed.')
    print('External HTTP status, Google indexing and Core Web Vitals require live checks.')


if __name__ == '__main__':
    main()
