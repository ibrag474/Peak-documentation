"""Build the self-contained Peak OS handbook."""

import argparse
import base64
from dataclasses import dataclass
from html import escape
import json
from mimetypes import guess_type
from pathlib import Path
import re
from string import Template
import unicodedata
from urllib.parse import unquote, urlsplit

from bs4 import BeautifulSoup, Comment, NavigableString, Tag
from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[1]
SECTIONS = {
    'start': 'Start here',
    'architecture': 'Architecture & design',
    'settings': 'System Settings & Wi-Fi',
    'desktop': 'Desktop Environment',
    'development': 'Development & release',
}
HEADING = re.compile(r'^h[1-6]$')
FILE_NAME = re.compile(r'^\d+-([a-z0-9]+(?:-[a-z0-9]+)*)$')
ID_REFERENCES = ('aria-labelledby', 'aria-describedby', 'aria-controls', 'for', 'headers')
SEARCH_BREAKS = {'p', 'pre', 'li', 'dt', 'dd', 'div', 'td', 'th', 'figcaption', 'tr', 'br'}
MARKDOWN = MarkdownIt('commonmark', {'html': True}).enable('table')


@dataclass
class Article:
    source: Path
    section: str
    key: str
    title: str
    fragment: BeautifulSoup


def compact(text):
    return ' '.join(text.split())


def slug(text):
    text = unicodedata.normalize('NFKD', text.casefold())
    return re.sub(r'[^a-z0-9]+', '-', text.encode('ascii', 'ignore').decode()).strip('-') or 'section'


def asset_url(reference):
    path = (ROOT / unquote(reference)).resolve()
    if not path.is_relative_to(ROOT / 'assets') or not path.is_file():
        raise ValueError(f'Asset must be a file in assets/: {reference}')
    mime = guess_type(path.name)[0]
    if mime is None or not mime.startswith('image/'):
        raise ValueError(f'Expected an image asset: {reference}')
    return f'data:{mime};base64,' + base64.b64encode(path.read_bytes()).decode('ascii')


def load_article(source, section):
    match = FILE_NAME.fullmatch(source.stem)
    if match is None:
        raise ValueError('Filename must start with an order number followed by a lowercase slug')
    text = source.read_text(encoding='utf-8')
    fragment = BeautifulSoup(MARKDOWN.render(text) if source.suffix == '.md' else text, 'html.parser')
    titles = fragment.find_all('h1')
    if len(titles) != 1 or not compact(titles[0].get_text()):
        raise ValueError('Expected exactly one nonempty level-one heading')
    return Article(source, section, match[1], compact(titles[0].get_text()), fragment)


def load_articles():
    articles = []
    content = ROOT / 'content'
    for directory in content.iterdir():
        if directory.is_dir() and directory.name not in SECTIONS:
            raise ValueError(f'Unknown section: {directory.name}')
    for section in SECTIONS:
        for path in sorted((content / section).iterdir()):
            if path.suffix not in {'.md', '.htmlfrag'}:
                continue
            try:
                articles.append(load_article(path, section))
            except ValueError as error:
                raise ValueError(f'{path.relative_to(ROOT)}: {error}') from error
    keys = [article.key for article in articles]
    if len(set(keys)) != len(keys) or 'overview' not in keys:
        raise ValueError('Article slugs must be unique and include overview')
    return articles


def prepare_article(article):
    fragment = article.fragment
    keys = {}
    for element in fragment.select('[id]'):
        original = element['id']
        if not original or original in keys:
            raise ValueError(f'Duplicate or empty ID: {original!r}')
        keys[original] = f'{article.key}--{original}'
        element['id'] = keys[original]

    for element in fragment.find_all(['h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'summary']):
        if element.name == 'h1':
            element['class'] = [*element.get('class', []), 'article-title']
            if article.key != 'overview':
                element.name = 'h2'
            continue
        if 'id' not in element.attrs:
            base = slug(element.get_text())
            key = base
            suffix = 2
            while key in keys:
                key = f'{base}-{suffix}'
                suffix += 1
            keys[key] = element['id'] = f'{article.key}--{key}'
        if element.name != 'summary':
            level = int(element.name[1])
            element['class'] = [*element.get('class', []), f'heading-{level}']
            if article.key != 'overview':
                element.name = f'h{min(level + 1, 6)}'
            element['tabindex'] = '-1'

    for element in fragment.find_all(True):
        if element.name in {'script', 'style', 'iframe', 'link', 'object', 'embed'}:
            raise ValueError(f'Move page-level <{element.name}> out of article content')
        for attr, value in list(element.attrs.items()):
            if attr.startswith('on') or attr == 'style':
                raise ValueError(f'Move {attr} out of article content')
            if attr in ID_REFERENCES:
                refs = value if isinstance(value, list) else value.split()
                element[attr] = ' '.join(keys.get(ref, ref) for ref in refs)
            elif isinstance(value, str) and 'url(#' in value:
                element[attr] = re.sub(r'url\(#([^)]*)\)', lambda m: f'url(#{keys.get(m[1], m[1])})', value)
        for attr in ('href', 'xlink:href'):
            href = element.get(attr, '')
            if href.startswith('#') and unquote(href[1:]) in keys:
                element[attr] = '#' + keys[unquote(href[1:])]
        if element.name == 'img':
            if 'srcset' in element.attrs or 'alt' not in element.attrs:
                raise ValueError('Images require an alt attribute and one local source')
            element['src'] = asset_url(element.get('src', ''))

    for table in fragment.find_all('table'):
        table.wrap(fragment.new_tag('div', attrs={'class': 'table-scroll', 'tabindex': '0'}))


def search_records(article):
    records = []
    anchor = article.key
    heading = ''
    text = []

    def collect():
        body = compact(''.join(text))
        if body or heading:
            records.append([anchor, article.key, article.title, heading, body])
        text.clear()

    for node in article.fragment.descendants:
        if isinstance(node, Tag):
            if node.has_attr('id') and (HEADING.fullmatch(node.name) or node.name == 'summary'):
                collect()
                anchor = node['id']
                heading = compact(node.get_text())
            elif node.name in SEARCH_BREAKS:
                text.append(' ')
        elif isinstance(node, NavigableString) and not isinstance(node, Comment):
            if not any(HEADING.fullmatch(parent.name) or parent.name in {'summary', 'nav'} for parent in node.parents):
                text.append(str(node))
    collect()
    return records


def validate_links(articles):
    document_ids = {'content', 'search-open', 'search-close', 'search-dialog', 'search-title', 'search-query',
                    'search-feedback', 'search-results', 'search-index'}
    for article in articles:
        for key in [article.key, *(element['id'] for element in article.fragment.select('[id]'))]:
            if key in document_ids:
                raise ValueError(f'{article.source.name}: Duplicate output ID: {key}')
            document_ids.add(key)
    for article in articles:
        for link in article.fragment.select('[href], [xlink\\:href]'):
            href = urlsplit(link.get('href', link.get('xlink:href')))
            if href.scheme in {'http', 'https', 'mailto'}:
                continue
            if href.scheme or href.netloc or not (href.path or href.fragment):
                raise ValueError(f'{article.source.name}: Invalid link: {href.geturl()}')
            if not href.path and unquote(href.fragment) not in document_ids:
                raise ValueError(f'{article.source.name}: Missing anchor: {href.fragment}')
            if href.path:
                path = (ROOT / unquote(href.path)).resolve()
                if not href.path.startswith('../') or not path.is_relative_to(ROOT.parent):
                    raise ValueError(f'{article.source.name}: Use a handbook anchor or a workspace-relative source link')


def render_navigation(articles):
    groups = []
    for key, name in SECTIONS.items():
        links = []
        for article in (item for item in articles if item.section == key):
            title = 'Overview' if article.key == 'overview' else article.title
            links.append(f'<li><a href="#{article.key}">{escape(title)}</a></li>')
        groups.append(f'<li><span>{escape(name)}</span><ul>{"".join(links)}</ul></li>')
    return '\n'.join(groups)


def render():
    articles = load_articles()
    for article in articles:
        try:
            prepare_article(article)
        except ValueError as error:
            raise ValueError(f'{article.source.name}: {error}') from error
    validate_links(articles)
    index = [record for article in articles for record in search_records(article)]
    body = '\n'.join(f'<article id="{item.key}" tabindex="-1">\n{item.fragment}</article>' for item in articles)
    src = ROOT / 'src'
    template = Template((src / 'shell.html.in').read_text(encoding='utf-8'))
    script = '\n'.join((src / name).read_text(encoding='utf-8') for name in ['handbook.js', 'copy-code.js'])
    styles = (src / 'handbook.css').read_text(encoding='utf-8')
    if '</script' in script.lower() or '</style' in styles.lower():
        raise ValueError('Inline assets must not contain closing HTML tags')
    return template.substitute(
        styles=styles, script=script, navigation=render_navigation(articles), body=body,
        logo=asset_url('assets/peak.svg'), search_index=escape(json.dumps(index, ensure_ascii=False), quote=False),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Verify that index.html matches the current sources')
    options = parser.parse_args()
    output = ROOT / 'index.html'
    try:
        html = render()
    except ValueError as error:
        raise SystemExit(str(error)) from error
    if options.check:
        if not output.is_file() or output.read_text(encoding='utf-8') != html:
            raise SystemExit('index.html is out of date. Run npm run docs:build.')
        print('index.html matches the current sources.')
    else:
        temporary = output.with_suffix('.html.tmp')
        temporary.write_text(html, encoding='utf-8')
        temporary.replace(output)
        print(f'Built {output} ({len(html.encode("utf-8")):,} bytes).')


if __name__ == '__main__':
    main()
