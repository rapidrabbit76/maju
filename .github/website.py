"""Build the Pages artifact from an explicit file list and GitHub release metadata."""
import json
from pathlib import Path
import re
import shutil
import sys


ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / 'site'
FILES = ('base.css', 'tokens.css', 'page.css', 'page.js', 'languages.js', 'face.js', 'install.sh',
         'images/concept.webp', 'images/agent-screen.webp', 'images/head-parts.webp', 'images/icon.png',
         'images/social.png', 'images/eyes.webp', 'images/full.webp',
         'samples/eyes.zip', 'samples/full.zip', 'samples/dice.zip', 'samples/focus.zip',
         'samples/pronounce.zip', 'samples/lab.zip')
ASSETS = {'Maju.apk', 'Maju.dmg', 'SHA256SUMS.txt'}


def render(releases):
    html = (SITE / 'index.html').read_text()
    stable = [r for r in releases if not r['draft'] and not r['prerelease']]
    if not stable:
        return html
    release = max(stable, key=lambda r: r['published_at'])
    tag = release['tag_name']
    files = {a['name'] for a in release['assets'] if a['state'] == 'uploaded' and a['size'] > 0}
    if not re.fullmatch(r'v\d+\.\d+\.\d+', tag) or not ASSETS <= files:
        return html
    base = f'https://github.com/rapidrabbit76/maju/releases/download/{tag}'
    for name in ASSETS:
        html = html.replace(f'data-asset="{name}" hidden', f'href="{base}/{name}"')
    return html.replace('data-i18n="access"', 'data-i18n="access" hidden').replace('data-i18n="verify" hidden', 'data-i18n="verify"')


if __name__ == '__main__':
    out = Path(sys.argv[1])
    out.mkdir()
    for name in FILES:
        source = SITE / name
        if source.resolve() != source or not source.is_file():
            raise ValueError(name)
        (out / name).parent.mkdir(exist_ok=True)
        shutil.copyfile(source, out / name)
    (out / 'index.html').write_text(render(json.load(sys.stdin)))
