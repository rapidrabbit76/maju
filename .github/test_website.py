import unittest
from zipfile import ZipFile

from website import ASSETS, FILES, ROOT, SITE, render


class Website(unittest.TestCase):
    def test_only_complete_stable_releases_have_downloads(self):
        assets = [dict(name=name, state='uploaded', size=10) for name in sorted(ASSETS)]
        release = dict(tag_name='v1.2.3', published_at='2026-01-01', assets=assets, draft=False, prerelease=False)
        for patch in [dict(assets=assets[:-1]), dict(prerelease=True), dict(draft=True), dict(tag_name='../x'),
                      dict(assets=[assets[0] | dict(size=0), *assets[1:]])]:
            self.assertEqual(render([release | patch]), render([]))
        html = render([release])
        for name in ASSETS:
            self.assertIn(f'/releases/download/v1.2.3/{name}"', html)
        self.assertNotIn('data-asset=', html)
        self.assertIn('data-i18n="access" hidden', html)
        self.assertNotIn('data-i18n="verify" hidden', html)

    def test_files_and_samples_match(self):
        web = ROOT / 'brain/maju/web'
        for name in FILES:
            file = SITE / name
            self.assertEqual(file.resolve(), file)
            self.assertTrue(file.is_file(), name)
            if file.suffix == '.zip':
                self.assertEqual(file.read_bytes(), (web / name).read_bytes())
                with ZipFile(file) as z:
                    self.assertIsNone(z.testzip())
                    for entry in z.namelist():
                        self.assertFalse(entry.startswith(('/', '.')) or '..' in entry.split('/'))
                        if 'plugin.json' in z.namelist():
                            origin = web.parent / 'sdk' if entry == 'maju_plugin.py' else ROOT / 'plugins' / file.stem
                            self.assertEqual(z.read(entry), (origin / entry).read_bytes())
        face = (web / 'face.js').read_text().splitlines()[1:]
        self.assertEqual([line.removeprefix('export ') for line in face], (SITE / 'face.js').read_text().splitlines()[1:])
