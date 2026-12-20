"""Import and verify the original Peak-authored articles."""

import argparse
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

from bs4 import BeautifulSoup, Comment

ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT.parent
ARTICLES = {
    'start/01-overview': 'peak-os/docs/index.html',
    'start/03-roadmap': 'peak-os/docs/roadmap.html',
    'architecture/01-architecture': 'peak-os/docs/architecture.html',
    'architecture/02-security': 'peak-os/docs/security.html',
    'architecture/03-design-system': 'peak-os/docs/design-system.html',
    'architecture/04-application-architecture': 'docs/Peak-OS-Architecture.html',
    'settings/00-getting-started': 'peak-os/docs/getting-started.html',
    'settings/01-wifi-settings': 'peak-os/docs/modules/wifi.html',
    'settings/02-wifi-api': 'peak-os/docs/api/wifi.html',
    'desktop/01-tabs-in-windows': 'docs/Peak-desktop-environment/peak-01-tabs-in-windows.html',
    'desktop/02-window-resizing': 'docs/Peak-desktop-environment/peak-02-window-resizing.html',
    'desktop/03-bottom-tab-bar': 'docs/Peak-desktop-environment/peak-03-the-dock.html',
    'desktop/04-custom-dock': 'docs/Peak-desktop-environment/peak-04-the-custom-dock.html',
    'desktop/05-minimize-maximize': 'docs/Peak-desktop-environment/peak-05-minimize-maximize-windows.html',
    'desktop/06-zero-tabs': 'docs/Peak-desktop-environment/peak-07-stay-open-with-zero-tabs.html',
    'development/01-development': 'peak-os/docs/development.html',
    'development/02-development-vm': 'docs/index.html',
    'development/03-debian-image': 'docs/Peak-OS-Debian-Image.html',
}
TARGETS = {WORKSPACE / path: key.split('/', 1)[1].split('-', 1)[1] for key, path in ARTICLES.items()}


def article_parts(document, source):
    main = document.main
    if main is None:
        raise ValueError(f'{source}: expected main content')
    if main.parent is document.body:
        return document.body.find_all(['header', 'nav', 'main', 'footer'], recursive=False)
    return [main]


def article_body(source):
    document = BeautifulSoup(source.read_text(encoding='utf-8'), 'html.parser')
    fragment = BeautifulSoup('', 'html.parser')
    for element in article_parts(document, source):
        if element is document.main:
            fragment.extend(element.contents[:])
        else:
            fragment.append(element)

    if source.name == 'Peak-OS-Architecture.html':
        # The original captions are provided by the original page's inline script.
        captions = dict(re.findall(r"(wifi|notes):'([^']+)'", document.script.string))
        if captions.keys() != {'wifi', 'notes'}:
            raise ValueError(f'{source}: expected both interactive request captions')
        figure = fragment.select_one('figure:has(.map)')
        figure['data-request-paths'] = ''
        figure.select_one('.tools')['hidden'] = ''
        caption = figure.figcaption
        overview = fragment.new_tag('span', attrs={'data-path-caption': 'all'})
        overview.extend(caption.contents[:])
        caption.append(overview)
        for path, text in captions.items():
            element = fragment.new_tag('span', attrs={'data-path-caption': path, 'hidden': ''})
            element.string = text
            caption.append(element)

    for link in fragment.select('a[href]'):
        href = urlsplit(link['href'])
        if href.scheme or href.netloc or not href.path:
            continue
        target = (source.parent / unquote(href.path)).resolve()
        if target in TARGETS:
            location = '#' + TARGETS[target]
            if href.fragment:
                location += '--' + href.fragment
            link['href'] = location
        elif target.is_relative_to(WORKSPACE):
            link['href'] = '../' + target.relative_to(WORKSPACE).as_posix()
            if href.fragment:
                link['href'] += '#' + href.fragment
        else:
            raise ValueError(f'{source}: source link leaves the workspace: {link["href"]}')
        if link['href'].startswith('../docs/Peak-Desktop-Environment/'):
            # The Desktop walkthroughs previously resolved these links under docs/.
            link['href'] = link['href'].replace('../docs/', '../', 1)

    return str(fragment).strip() + '\n'


def verify_rendered(output):
    def words(parts):
        return [word for part in parts for string in part.find_all(string=True)
                if not isinstance(string, Comment) for word in string.split()]

    totals = dict.fromkeys(('pre', 'table', 'svg', 'details'), 0)
    for source, key in TARGETS.items():
        original = BeautifulSoup(source.read_text(encoding='utf-8'), 'html.parser')
        parts = article_parts(original, source)
        rendered = output.find('article', id=key)
        if rendered is None:
            raise ValueError(f'Missing article: {key}')
        for caption in rendered.select('[data-path-caption]:not([data-path-caption=all])'):
            if caption.get_text() not in original.script.string:
                raise ValueError(f'{key}: interactive caption differs from source')
            caption.decompose()
        if words(parts) != words([rendered]):
            raise ValueError(f'{key}: article text differs from source')
        for name in totals:
            previous = [node for part in parts for node in part.find_all(name)]
            current = rendered.find_all(name)
            if len(current) != len(previous):
                raise ValueError(f'{key}: number of <{name}> elements differs from source')
            if name == 'pre' and [node.get_text() for node in current] != [node.get_text() for node in previous]:
                raise ValueError(f'{key}: preformatted text differs from source')
            totals[name] += len(previous)
    print(f'Generated handbook preserves {totals["pre"]} code blocks, {totals["table"]} tables, '
          f'{totals["svg"]} SVGs, and {totals["details"]} disclosures.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--import', dest='import_articles', action='store_true')
    action.add_argument('--verify', action='store_true')
    options = parser.parse_args()

    differences = []
    for name, relative in ARTICLES.items():
        source = WORKSPACE / relative
        destination = ROOT / 'content' / (name + '.htmlfrag')
        expected = article_body(source)
        if options.import_articles:
            destination.parent.mkdir(exist_ok=True, parents=True)
            with destination.open('x', encoding='utf-8') as file:
                file.write(expected)
        elif destination.read_text(encoding='utf-8') != expected:
            differences.append(relative)

    if differences:
        raise SystemExit('Articles that differ from the original imports:\n' + '\n'.join(differences))
    print(f'{len(ARTICLES)} articles ' + ('imported.' if options.import_articles else 'match their original imports.'))
    if options.verify:
        rendered = BeautifulSoup((ROOT / 'index.html').read_text(encoding='utf-8'), 'html.parser')
        verify_rendered(rendered)


if __name__ == '__main__':
    main()
