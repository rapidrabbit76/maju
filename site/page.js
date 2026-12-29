const picker = document.getElementById('language')
const labels = document.querySelectorAll('[data-i18n]')
const images = document.querySelectorAll('[data-alt]')
const guides = Array.from(document.querySelectorAll('a[data-ko]'), link => [link, link.href])
const english = Object.fromEntries([
  ...Array.from(labels, el => [el.dataset.i18n, el.textContent]),
  ...Array.from(images, img => [img.dataset.alt, img.alt]),
])

function showLanguage(lang) {
  const strings = translations[lang] || english
  picker.value = lang
  document.documentElement.lang = lang
  for (const el of labels) el.textContent = strings[el.dataset.i18n]
  for (const img of images) img.alt = strings[img.dataset.alt]
  for (const [link, href] of guides) {
    link.href = lang === 'ko' ? `https://github.com/rapidrabbit76/maju/blob/main/${link.dataset.ko}` : href
  }
  for (const link of document.querySelectorAll('[data-doc]')) {
    link.href = `https://github.com/rapidrabbit76/maju/blob/main/docs/${link.dataset.doc}${lang === 'ko' ? '.ko' : ''}.md`
  }
  document.title = `Maju · ${strings.headline} ${strings.accent}`
}

const preference = 'maju.site.language'
let language = navigator.language.split('-')[0]
try { language = localStorage.getItem(preference) || language } catch {}
showLanguage(Array.from(picker.options).some(o => o.value === language) ? language : 'en')
picker.addEventListener('change', () => {
  showLanguage(picker.value)
  try { localStorage.setItem(preference, picker.value) } catch {}
})

const canvas = document.getElementById('face')
const face = new Face(canvas, {style: {color: '#ddfaff', cheeks: true, mouth: 'flat'}})
still.addEventListener('change', () => face.set({look: [0, 0]}))
addEventListener('pointermove', e => {
  if (still.matches) return
  const box = canvas.getBoundingClientRect()
  const clamp = v => Math.max(-1, Math.min(1, v))
  face.set({look: [clamp((e.clientX - box.x - box.width / 2) * 3 / innerWidth),
                   clamp((e.clientY - box.y - box.height / 2) * 3 / innerHeight)]})
}, {passive: true})

const moods = document.querySelectorAll('[data-mood]')
for (const button of moods) button.addEventListener('click', () => {
  const active = button.getAttribute('aria-pressed') !== 'true'
  for (const other of moods) other.setAttribute('aria-pressed', String(active && button === other))
  face.feel(active ? button.dataset.mood : 'neutral', Infinity)
})

for (const link of document.querySelectorAll('#plugins a[download]')) {
  link.setAttribute('aria-label', `${link.parentElement.querySelector('h3').textContent} ZIP ↓`)
}
