#!/usr/bin/env python3
"""Build a static archive; service UIs become explicit live-host entry pages."""
import html
import os
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import shutil
from urllib.parse import urljoin, urlsplit, unquote

import continuum
from continuum_sources import resolve, ordinary
from site_sync import ROOT, files, read_public

OUT = ROOT / '_site'
LIVE = 'https://sol.system42.one'
STATIC = 'https://davidlones.github.io'
SERVICE_ALIASES = ['chat', 'dashboard', 'start', 'radio', 'services/desk', 'unified-clock', 'sol-ai', 'push', 'webcam-feed', 'youtube-transcript-search', 'zip-drive', 'api-reference', 'personality-quiz']
# These need generated catalogs, server aliases or parent service state even when
# their HTML does not contain an inline /api/ request.
LIVE_ONLY = set(continuum.POLICY['live_only'])
GUARDS = ['hydrateAssistantHistory', 'initializeAssistantBroadcastPolling',
          'initializePublicPushNotifications', 'refreshSecondaryFeatureMinecraftStatus',
          'startSecondaryFeatureStatusRefresh', 'scheduleSecondaryFeatureToast',
          'requestAssistantImmersionNarration', 'scheduleAssistantSuggestionPrefetch',
          'scheduleAssistantReadAloudPrefetch', 'scheduleAssistantPageContextSync',
          'refreshArchiveCounter', 'prefetchAssistantPreviewSpeech']
LIVE_ACTIONS = {'askDesktopAssistant': '/chat', 'readCurrentPageAloud': '/',
                'speakCurrentAssistantMessage': '/', 'playAssistantBuiltInAudio': '/?assistant=show'}


def title(text, fallback):
    match = re.search(r'<title[^>]*>(.*?)</title>', text, re.I | re.S)
    return html.unescape(re.sub('<[^>]+>', '', match.group(1))).strip() if match else fallback


def landing(label, path):
    url = LIVE + '/' + path.lstrip('/')
    if url.endswith('/index.html'):
        url = url[:-10]
    return f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(label)} — live service</title><link rel="stylesheet" href="/pages/archive.css">
<main><h1>{html.escape(label)}</h1><p>This feature runs on the Sol home server. GitHub Pages hosts the static desktop and archive.</p>
<p><a class="primary" href="{html.escape(url, quote=True)}" target="_top">Open live service at sol.system42.one</a></p>
<p>Models, radio receivers, authenticated controls and APIs stay on the live server.</p>
<p><a href="/">Desktop</a> · <a href="/archive.html">Static archive</a> · <a href="/live-services.html">Live services</a></p></main></html>'''


def exists(path):
    p = OUT / unquote(path).lstrip('/')
    return p.is_file() or (p / 'index.html').is_file()


def route(value, current):
    if not value or value.startswith(('#', 'data:', 'javascript:', 'mailto:', 'tel:', 'blob:')):
        return value
    parsed = urlsplit(value)
    if parsed.netloc == 'sol.system42.one' and exists(parsed.path) and parsed.path and not parsed.query and parsed.path.rstrip('/').removesuffix('/index.html') not in {'/'+n.removesuffix('/index.html') for n in LIVE_ONLY.union(SERVICE_ALIASES)}:
        value = parsed._replace(scheme='',netloc='').geturl()
    elif parsed.scheme or parsed.netloc:
        return value
    resolved = urlsplit(urljoin(STATIC + '/' + current, value))
    path = resolved.path
    # Existing static files stay local; everything else has an explicit live origin.
    if exists(path):
        return path + ('?' + resolved.query if resolved.query else '') + ('#' + resolved.fragment if resolved.fragment else '')
    if continuum.POLICY['external'] != 'link': raise ValueError('Unresolved dependency: '+path)
    return LIVE + path + ('?' + resolved.query if resolved.query else '') + ('#' + resolved.fragment if resolved.fragment else '')


class Rewrite(HTMLParser):
    def __init__(self, current):
        super().__init__(convert_charrefs=False)
        self.current, self.output = current, []

    def handle_starttag(self, tag, attrs):
        values = []
        for key, value in attrs:
            if (tag != 'link' or dict(attrs).get('rel') != 'canonical') and value is not None and key in {'href', 'src', 'poster', 'action', 'data-link'}:
                if not (value.startswith(LIVE) and (self.current == 'live-services.html' or value.endswith('.webp') and tag == 'a')):
                    value = route(value, self.current)
            if value is not None and key == 'srcset':
                value = ', '.join(' '.join([route(part.strip().split()[0], self.current), *part.strip().split()[1:]]) for part in value.split(',') if part.strip())
            values.append(key if value is None else f'{key}="{html.escape(value, quote=True)}"')
        self.output.append('<' + tag + (' ' + ' '.join(values) if values else '') + '>')

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag): self.output.append(f'</{tag}>')
    def handle_data(self, data): self.output.append(data)
    def handle_entityref(self, name): self.output.append(f'&{name};')
    def handle_charref(self, name): self.output.append(f'&#{name};')
    def handle_comment(self, data): self.output.append(f'<!--{data}-->')
    def handle_decl(self, data): self.output.append(f'<!{data}>')


def guard(text, name, statement='return;'):
    pattern = rf'(^[ \t]*(?:async )?function {name}\([^\n]*\{{\n)'
    text, count = re.subn(pattern, lambda m: m[1] + f'    if (window.SOL_STATIC_ARCHIVE) {{ {statement} }}\n', text, flags=re.M)
    if count != 1:
        raise ValueError(f'Static adapter needs review: expected one {name}, found {count}')
    return text


def adapt_desktop(text):
    text = text.replace('<head>', '<head>\n<script src="/pages/archive-mode.js"></script><script defer src="/pages/continuum.js"></script>', 1)
    for name in GUARDS:
        text = guard(text, name)
    for name, path in LIVE_ACTIONS.items():
        text = guard(text, name, f'window.solOpenLiveService({json.dumps(path)}); return;')
    # Caddy supplies these aliases on the live host; Pages needs physical paths.
    text = text.replace("window.location.pathname === '/gui'", "window.location.pathname.replace(/\\/$/, '') === '/gui'")
    text = text.replace('new URL(href, window.location.href)', 'new URL(href, document.baseURI)')
    text = text.replace("new URL('programs/media-player.html', window.location.href)", "new URL('programs/media-player.html', document.baseURI)")
    # Keep the archive entry focused on the desktop; the live site's featured service remains linked.
    text = text.replace("const featuredWin = openLinkedResourceWindow(ROOT_FEATURED_POST.href, ROOT_FEATURED_POST.title);", "const featuredWin = null; // Static archive opens on the desktop.")
    # Literal runtime/media resources referenced inside JavaScript, including template URLs.
    text = re.sub(r'([\'\"`])(/(?:audio|video|downloads|api|push)/)', lambda m: m[1] + LIVE + m[2], text)
    return text


def main():
    if OUT.exists(): shutil.rmtree(OUT)
    OUT.mkdir()
    legacy = json.loads((ROOT / 'config/legacy-files.json').read_text())
    excluded = continuum.POLICY['exclude']
    legacy = [n for n in legacy if n not in excluded]
    for name in legacy:
        source = ordinary(ROOT, name)
        if source.is_symlink() or not source.is_file(): raise ValueError(f'Legacy file unavailable: {name}')
        for target in [OUT / name, OUT / 'experiments' / name]:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
    managed = [n for n in files() if n not in excluded]
    for name in managed:
        target = OUT / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(read_public(ordinary(ROOT / 'site', name)))
    for index_path in [OUT/'posts/index.json', OUT/'experiments/posts/index.json']:
        posts = json.loads(index_path.read_text())
        posts['posts'] = [post for post in posts['posts'] if post.get('file') not in excluded]
        continuum.save(index_path,posts)
    sitemap = OUT/'sitemap.html'
    sitemap.write_text(''.join(line for line in sitemap.read_text().splitlines(True) if not any(n in line for n in excluded)))
    for name, record in continuum.SUPPLEMENTS.items():
        data = resolve(ROOT/'supplements',name,record['sha256'])
        target = OUT/name
        target.parent.mkdir(parents=True,exist_ok=True)
        with target.open('xb') as f: f.write(data)
    (OUT/'pages').mkdir()
    for asset in ['archive-mode.js','archive.css','continuum.js','document.js']:
        shutil.copyfile(ordinary(ROOT/'pages',asset),OUT/'pages'/asset)
    # One reviewed source for both desktop installations and the historic Pages URL.
    for src, dst in [('programs/eclipse.html','eclipse.html'),('assets/eclipse.js','eclipse.js')]:
        shutil.copyfile(ordinary(ROOT/'site',src),OUT/'pages'/dst)
    continuum.readers_and_map(OUT)
    fallback = os.environ.get('CONTINUUM_FALLBACK') == 'true'
    if fallback:
        bar = OUT/'pages/archive-mode.js'
        bar.write_text(bar.read_text().replace('<a href="/?mode=timeline">◷ Continuum</a>', '<strong>Sol archive</strong>'))
        (OUT/'pages/continuum.js').write_text('// Navigator disabled for fallback build.\n')
    else:
        continuum.history()
    services, adapted = [], []
    for name in managed:
        if not name.endswith(('.html', '.htm')) or name == 'index.html': continue
        target = OUT / name
        text = target.read_text()
        if name == 'programs/hold-narration-timeline.html':
            text = text.replace("trackAudio.src = track.audio_src || '';",
                                "trackAudio.src = new URL(track.audio_src, 'https://sol.system42.one').href;")
            text = text.replace('</body>', '<p>Audio requires the live SOL server. Cue editing works here.</p></body>')
            target.write_text(text)
            adapted.append(name)
        # No client-side proxying of same-origin service applications from Pages.
        if name in LIVE_ONLY:
            services.append({'path': name, 'title': title(text, name)})
            target.write_text(landing(title(text, name), name))
        elif re.search(r'/api/|new WebSocket|new EventSource|/push/', text):
            adapted.append(name)
            if name == 'david-gpt2-gemma.html':
                text = text.replace('return prepareNarrationAudio();', "narrationStatus.textContent = 'Transcript available here. Open the live version for audio.';")
                text = text.replace('scenes · local Early voice','scenes · archived transcript')
                text = re.sub(r'(<a href=")(/assets/david-gpt2-generation-001/[^"]+.webp")', r'\1'+LIVE+r'\2', text)

            # Keep the document and local scripts. Disable submissions and remote connections.
            policy = """<meta http-equiv="Content-Security-Policy" content="connect-src 'self'; form-action 'none'; frame-src 'none'; object-src 'none'"><script src="/pages/document.js"></script>"""
            target.write_text(re.sub(r'<head[^>]*>',lambda m:m[0]+policy,text,count=1,flags=re.I))
    for name in SERVICE_ALIASES:
        p = OUT / name / 'index.html'
        if not p.exists():
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(landing(name.replace('-', ' ').title(), name))
            services.append({'path': name, 'title': name})
    (OUT/'api-reference/index.html').write_bytes((OUT/'documents/api-reference.html').read_bytes())
    services = [s for s in services if s['path']!='api-reference']
    desktop = adapt_desktop((OUT / 'index.html').read_text())
    (OUT / 'index.html').write_text(desktop)
    (OUT / 'gui').mkdir(exist_ok=True)
    (OUT / 'gui/index.html').write_text(desktop.replace('<head>', '<head><base href="/">', 1))
    index = []
    for name in managed:
        if not name.startswith('assets/') and name.endswith(('.html', '.md')):
            text = (ROOT / 'site' / name).read_text()
            index.append({'id': name.replace('/', '-').replace('.', '-'), 'file': name, 'href': name,
                          'title': title(text, name), 'type': 'md' if name.endswith('.md') else 'html',
                          'source': 'www', 'private': False})
    # Only the reviewed surviving public screenplay, never guessed drive editions.
    screenplay = OUT/'screenplay-logs'
    screenplay.mkdir()
    reader = OUT/'documents/generation-001-lineage.html'
    (screenplay/'index.html').write_text(continuum.readers.page(
        'knowledge', 'Screenplay Drive',
        '<p>One public screenplay is preserved in this edition. Other editions are unverified.</p>'
        '<p><a href="/documents/generation-001-lineage.html">Generation 001 · The lineage enters the orb</a></p>'
        '<p><a href="/sitemap.html?drive=screenplays">Browse the drive</a></p>'))
    (OUT/'documents/knowledge.html').write_bytes((screenplay/'index.html').read_bytes())
    (screenplay/'generation-001.html').write_bytes(reader.read_bytes())
    index.append(dict(id='lineage-001',title='Generation 001 · The lineage enters the orb',
                      file='screenplay-logs/generation-001.html',href='screenplay-logs/generation-001.html',
                      type='html',source='www',series='Generation 001',private=False))
    index.append(dict(id='screenplays',title='Screenplay Drive',file='screenplay-logs/index.html',
                      href='screenplay-logs/',type='html',source='www',private=False))
    sitemap.write_text(sitemap.read_text().replace('semanticMatches = await searchKnowledge(query, token) || [];',
                                                 'semanticMatches = []; // Static archive uses local matches.'))
    (OUT / 'site-index.json').write_text(json.dumps(index, indent=2) + '\n')
    (OUT / 'knowledge-index.json').write_text('{"posts": []}\n')
    links = '\n'.join(f'<li><a href="/{html.escape(x["file"], quote=True)}">{html.escape(x["title"])}</a></li>' for x in index)
    old = '\n'.join(f'<li><a href="/experiments/{html.escape(n, quote=True)}">{html.escape(n)}</a></li>' for n in legacy if n.endswith(('.html', '.htm')))
    (OUT / 'archive.html').write_text(f'<!doctype html><html lang="en"><meta charset="utf-8"><title>Sol static archive</title><link rel="stylesheet" href="/pages/archive.css"><main><h1>Sol static archive</h1><p><a href="/">Desktop</a> · <a href="/live-services.html">Live services</a></p><p><a href="/documents/">Document readers</a> · <a href="/?mode=timeline">SOL Continuum</a></p><h2>Current public source</h2><ul>{links}</ul><h2>Earlier experiments</h2><ul>{old}</ul></main></html>')
    if fallback:
        archive = OUT/'archive.html'
        archive.write_text(archive.read_text().replace(' · <a href="/?mode=timeline">SOL Continuum</a>', ''))
    slinks = '\n'.join(f'<li><a href="{LIVE}/{html.escape(x["path"], quote=True)}">{html.escape(x["title"])}</a></li>' for x in services)
    (OUT / 'live-services.html').write_text(f'<!doctype html><html lang="en"><meta charset="utf-8"><title>Sol live services</title><link rel="stylesheet" href="/pages/archive.css"><main><h1>Live services</h1><p>These run on <a href="{LIVE}">sol.system42.one</a>. GitHub Pages runs no models, radio receivers, authenticated controls or APIs.</p><ul>{slinks}</ul><p><a href="/">Desktop</a> · <a href="/archive.html">Archive</a></p></main></html>')
    # All files exist before resolving references, including newly generated routes.
    for p in sorted(OUT.rglob('*.html')):
        current = str(p.relative_to(OUT))
        parser = Rewrite('index.html' if current == 'gui/index.html' else current)
        parser.feed(p.read_text())
        p.write_text(''.join(parser.output))
    for p in OUT.rglob('*.css'):
        p.write_text(re.sub(r'url\(([\'\"]?)([^)\'\"]+)\1\)', lambda m: 'url(' + m[1] + route(m[2], str(p.relative_to(OUT))) + m[1] + ')', p.read_text()))
    (OUT / '.nojekyll').touch()
    (OUT / 'robots.txt').write_text(f'User-agent: *\nAllow: /\nSitemap: {STATIC}/sitemap.xml\n')
    index += [{'file':p.relative_to(OUT).as_posix()} for p in sorted((OUT/'documents').glob('*.html'))]
    index += [{'file':'root-capabilities.html'}]
    (OUT / 'sitemap.xml').write_text('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + ''.join('<url><loc>' + html.escape(STATIC + '/' + (x['file'].removesuffix('index.html') if x['file']=='index.html' or x['file'].endswith('/index.html') else x['file'])) + '</loc></url>' for x in index if x['file'].endswith('.html')) + '</urlset>')
    continuum.inventory(OUT, services, adapted)
    (ROOT / 'build-report.json').write_text(json.dumps({'managed_files': len(managed), 'legacy_files': len(legacy), 'live_service_pages': services}, indent=2) + '\n')
    print(f'Built {OUT}: {len(managed)} managed files; {len(legacy)} preserved legacy files; {len(services)} service entry pages')


if __name__ == '__main__': main()
