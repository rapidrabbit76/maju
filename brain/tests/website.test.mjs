import assert from 'node:assert/strict'
import {readFileSync, existsSync} from 'node:fs'
import {test} from 'node:test'
import {runInNewContext} from 'node:vm'

const root = new URL('../../', import.meta.url)
const read = name => readFileSync(new URL(name, root), 'utf8')
const html = read('site/index.html')

test('all site languages cover the same labels and image descriptions', () => {
  const keys = new Set([...html.matchAll(/data-(?:i18n|alt)="([^"]+)"/g)].map(m => m[1]))
  const translations = runInNewContext(read('site/languages.js') + '\ntranslations')
  assert.deepEqual(Object.keys(translations).sort(), ['ja', 'ko', 'zh'])
  for (const labels of Object.values(translations)) {
    assert.deepEqual(new Set(Object.keys(labels)), keys)
    for (const value of Object.values(labels)) assert.ok(value.trim())
  }
})

test('landing page links point to included files and visible guide headings', () => {
  for (const [, attr, value] of html.matchAll(/(href|src|data-ko|data-doc)="([^"]+)"/g)) {
    if (value.startsWith('#')) {
      assert.ok(html.includes(`id="${value.slice(1)}"`), value)
      continue
    }
    const paths = attr === 'data-doc' ? [`docs/${value}.md`, `docs/${value}.ko.md`]
      : attr === 'data-ko' ? [value]
      : value.startsWith('https:') ? [value.match(/^https:\/\/github.com\/rapidrabbit76\/maju\/(?:blob|tree)\/main\/(.+)$/)?.[1]].filter(Boolean)
      : [`site/${value}`]
    for (const path of paths) {
      const [file, anchor] = path.split('#')
      assert.ok(existsSync(new URL(file, root)), path)
      if (!anchor) continue
      const headings = read(file).replace(/<!--[\s\S]*?-->/g, '').match(/^#+ .+$/gm)
      assert.ok(headings.some(h => h.replace(/^#+ /, '').toLowerCase().replaceAll(' ', '-') === anchor), path)
    }
  }
})
