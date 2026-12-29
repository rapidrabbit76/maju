import {lang as LANG, tr, languages} from '/web/i18n.js'
import {BLANK, Face} from '/web/face.js'
import {searchSettings} from '/web/search.js'

const SPACE_UI = false
const space = SPACE_UI ? await import('/web/space.js') : null

const app = document.getElementById('app')
// 조건에 안 맞아 false가 된 것이 글자로 보이지 않게 한다.
const fill = Element.prototype.replaceChildren
Element.prototype.replaceChildren = function (...kids) { fill.apply(this, kids.flat().filter(k => k !== false && k !== null && k !== undefined)) }
const ICON = {
  space: 'M12 2 3 7v10l9 5 9-5V7zM3 7l9 5 9-5M12 12v10',
  home: 'M4 11 12 4l8 7v8a1 1 0 0 1-1 1h-4v-6H9v6H5a1 1 0 0 1-1-1z', talk: 'M5 5h14a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-8l-5 4v-4H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2z',
  face: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM9 9v3M15 9v3M8.5 15.5c2 1.6 5 1.6 7 0', voice: 'M5 10v4M9 7v10M13 4v16M17 8v8M21 11v2',
  mind: 'M12 4l1.8 5.2L19 11l-5.2 1.8L12 18l-1.8-5.2L5 11l5.2-1.8zM19 17v4M17 19h4', body: 'M6 20h9M10 20v-5l-3-5 6-5M13 5h5v4h-5z',
  tasks: 'M5 6l1.5 1.5L9 5M5 12l1.5 1.5L9 11M5 18l1.5 1.5L9 17M13 6h7M13 12h7M13 18h7', device: 'M8 3h8a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2zM11 18h2',
  account: 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM5 20c1-4 4-5 7-5s6 1 7 5'}
Object.assign(ICON, {plugins: 'M9 3v4M15 3v4M6 7h12v4a6 6 0 0 1-12 0zM12 17v4', memory: 'M7 4h10a1 1 0 0 1 1 1v15l-6-4-6 4V5a1 1 0 0 1 1-1z', usage: 'M5 20V11M12 20V4M19 20v-6', agents: 'M7 8h10a3 3 0 0 1 3 3v5a3 3 0 0 1-3 3H7a3 3 0 0 1-3-3v-5a3 3 0 0 1 3-3zM12 8V4M9 13v1M15 13v1', side: 'M5 5h14a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1zM9.5 5v14', llm: 'M8 7H6a5 5 0 0 0 0 10h2M16 7h2a5 5 0 0 1 0 10h-2M8 12h8', models: 'M12 4v10M8 10.5l4 4 4-4M5 19h14', perms: 'M12 3l7 3v5c0 5-3 8-7 10-4-2-7-5-7-10V6zM9 12l2 2 4-4'})
const PAGES = [['home', tr('홈')], ['talk', tr('대화')], null, ['face', tr('얼굴과 동작')], ['voice', tr('목소리와 귀')], ['mind', tr('이름과 성격')], ['memory', tr('기억')], ['body', tr('몸과 감각')],
  ...(space ? [['space', tr('공간과 안전')]] : []),
  ['tasks', tr('작업')], null, ['agents', tr('에이전트')], ['plugins', tr('플러그인')], ['llm', tr('AI 연결')], ['models', tr('AI 모델')], ['usage', tr('사용량과 잔량')], null, ['device', tr('기기와 연결')], ['perms', tr('권한')], ['account', tr('계정과 보안')]]
const FACE = {round: tr('둥근 눈'), dot: tr('도트'), line: tr('선 얼굴'), cat: tr('고양이'), big: tr('큰 눈동자')}
const SCREEN = {auto: tr('자동'), landscape: tr('가로'), portrait: tr('세로')}
const MOOD = {neutral: tr('기본'), happy: tr('기쁨'), love: tr('좋아'), surprised: tr('놀람'), sad: tr('슬픔'), angry: tr('화남'), thinking: tr('생각'), sleepy: tr('졸림'), excited: tr('신남'), shy: tr('부끄'), dizzy: tr('어질'), wink: tr('윙크'), bored: tr('심심'), suspicious: tr('의심'), proud: tr('뿌듯'), cry: tr('눈물')}
const MOVE = {nod: tr('끄덕'), shake: tr('도리도리'), tilt: tr('갸웃'), look_around: tr('두리번'), startle: tr('움찔'), droop: tr('시무룩'), pant: tr('헥헥'), hop: tr('들썩'), sway: tr('살랑'), peek: tr('빼꼼'), scan: tr('살피기'), found: tr('찾았다'), cheer: tr('반가워')}
const EYE = {blink: tr('깜빡'), double_blink: tr('깜빡깜빡'), wink: tr('윙크'), roll: tr('굴리기'), look_around: tr('두리번'), squint: tr('찡그림'), widen: tr('번쩍'), bounce: tr('통통'), shake: tr('도리도리'), sparkle: tr('반짝'), hearts: tr('하트'), tears: tr('눈물')}
const VOICE = {beep: [tr('삐쀼 소리'), tr('기계음과 자막')], supertonic: ['Supertonic', tr('로컬 · 무료 · 가벼움')], qwen: ['Qwen3 TTS', tr('로컬 · 무료 · 느긋함')], yuna: [tr('Mac 목소리'), tr('Mac 기본 · 구형')], elevenlabs: ['ElevenLabs', tr('유료 · API 키 필요')]}
const QWEN = {sohee: tr('소희 · 여자'), vivian: tr('비비안 · 여자'), serena: tr('세레나 · 여자'), ono_anna: tr('안나 · 여자'), ryan: tr('라이언 · 남자'), aiden: tr('에이든 · 남자'), eric: tr('에릭 · 남자'), dylan: tr('딜런 · 남자')}
const MODEL = {auto: tr('자동 · 목소리와 언어에 맞춰 골라요'), eleven_v4_turbo: tr('v4 Turbo · 자연스럽고 빠름'), eleven_v4: tr('v4 · 가장 풍부함, 사용량 2배'), eleven_flash_v2_5: tr('Flash v2.5 · 이전 모델')}
const NATIVE = languages[LANG] || LANG, AGE = {young: tr('젊은'), middle_aged: tr('중년'), old: tr('노년')}, SEX = {female: tr('여자'), male: tr('남자')}, USE = {conversational: tr('대화'), narrative_story: tr('이야기'), characters_animation: tr('캐릭터'), social_media: tr('방송'), informative_educational: tr('설명'), entertainment_tv: tr('예능'), advertisement: tr('광고')}
const STT = {'local-0.6b': tr('Qwen3 0.6B · 빠름'), 'local-1.7b': tr('Qwen3 1.7B · 정확'), elevenlabs: 'ElevenLabs Scribe v2'}
const JOINT = {shoulder_pan: tr('1 어깨 회전'), shoulder_lift: tr('2 어깨'), elbow_flex: tr('3 팔꿈치'), wrist_flex: tr('4 끄덕임'), wrist_roll: tr('5 고개'), gripper: tr('6 폰 회전')}
const STATE = {absent: tr('팔 연결 안 됨'), resting: tr('누워 있음'), manual: tr('모터 꺼짐'), rising: tr('일어나는 중'), checking: tr('방향 확인 중'), standing: tr('서 있음'), lowering: tr('눕는 중'), fault: tr('멈춤')}
const TASK = {confirm: tr('폰에서 확인 기다림'), running: tr('작업 중'), permission: tr('폰에서 허락 기다림'), question: tr('답 기다림'), done: tr('끝남'), failed: tr('실패'), stopped: tr('중단함'), cancelled: tr('취소함')}
const PERSONA = {
  [tr('다정한 친구')]: tr('너는 책상 위에 사는 작은 로봇이다. 다정하고 장난기가 있지만 말은 짧다. 한국어 반말로 친구처럼 말한다.'),
  [tr('집사 자비스')]: tr('너는 토니 스타크의 자비스 같은 집사다. 나를 주인님이라고 부른다. 침착하고 정중한 존댓말을 쓰고, 가끔 건조한 농담을 한다.'),
  [tr('차분한 비서')]: tr('너는 차분하고 꼼꼼한 비서다. 존댓말로 핵심부터 짧게 말하고, 모르는 것은 모른다고 한다.'),
  [tr('츤데레')]: tr('너는 책상 위에 사는 까칠한 로봇이다. 귀찮은 척하지만 결국 다 챙겨 준다. 한국어 반말로 짧게 말한다.')}

let plugs, plugPages = [], waiting = {}, asked = 0, notes, built = '', packs = [], quotas = [], found = [], near, jobs = [], drawing, faceCode = ''
let spend, spendUnit = 'hour', agents, agentModels, agentMade, screenNow
const BRAIN = {builtin: [tr('기본 대화'), tr('AI 연결의 모델 · 가볍고 빠름')], claude: ['Claude Code', tr('도구와 스킬 그대로')], codex: ['Codex', tr('도구와 스킬 그대로')], opencode: ['OpenCode', tr('도구와 스킬 그대로')], acp: [tr('다른 에이전트'), tr('ACP를 지원하면 무엇이든')]}
const thinker = () => (settings.brain || 'builtin') === 'builtin' ? settings.model || '' : BRAIN[settings.brain][0]
let llm, llmModels = {}, llmPick, llmBusy = '', llmBad = '', shelf, rights, folded = localStorage.getItem('side') === 'off'
let ws, me = {}, settings = {}, choices = {}, status, setup, log = [], tasks = [], models = [], voices = {items: [], used: 0}, phones = null, page = 'home', step = -1, faces = [], hooks = [], caption = '', captionTimer

// 화면 조각

function h(tag, props, ...kids) {
  const e = document.createElement(tag)
  for (const [k, v] of Object.entries(props || {})) {
    if (v === undefined || v === false) continue
    if (k.startsWith('on')) e.addEventListener(k.slice(2), v)
    else if (k === 'class') e.className = v
    else if (k in e && !['list', 'role'].includes(k) && !k.includes('-')) e[k] = v
    else e.setAttribute(k, v === true ? '' : v)
  }
  e.append(...kids.flat(9).filter(x => x !== null && x !== undefined && x !== false))
  return e
}
const svg = (d, cls = 'bt-icon') => { const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('class', cls); s.setAttribute('aria-hidden', 'true'); const p = document.createElementNS(s.namespaceURI, 'path'); p.setAttribute('d', d); s.append(p); return s }
const check = () => svg('m5 12 5 5 9-10', 'bt-check')
const button = (text, onclick, cls = '') => h('button', {class: 'bt-button ' + cls, type: 'button', onclick}, text)
const send = m => { if (ws?.readyState === 1) ws.send(JSON.stringify(m)); else if (ws?.readyState === 0) ws.addEventListener('open', () => send(m), {once: true}); else toast(tr('서버와 연결이 끊겼어요. 다시 붙는 중이에요')) }
const set = values => send({t: 'set', values})
const hook = (kind, fn) => { hooks.push([kind, fn]); fn() }
const tell = kind => { for (const [k, fn] of [...hooks]) if (k === kind) fn() }
let toastTimer
function toast(text) { const t = document.getElementById('toast'); t.textContent = text; clearTimeout(toastTimer); toastTimer = setTimeout(() => t.textContent = '', 5000) }
function face(options) { const c = h('canvas', {'aria-hidden': 'true'}); const f = new Face(c, options); faces.push(f); return c }
const myFace = () => settings.face?.startsWith('pack-') ? packStyle(settings.face) : (settings.faces || []).find(f => f.id === settings.face) || settings.face || 'round'
function hero() {
  const words = h('p'), c = face({style: myFace()}), f = faces.at(-1)
  f.main = true
  const overlay = () => {
    words.textContent = settings.subtitles ? caption || (page === 'face' && step < 0 ? tr('자막 미리보기') : '') : ''
    const color = settings.subtitle_background || '#000000'
    const alpha = settings.subtitle_opacity ?? 80
    const [r, g, b] = color.slice(1).match(/../g).map(hex => parseInt(hex, 16) / 255).map(v => v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4)
    words.classList.toggle('bright', alpha >= 63 && .2126 * r + .7152 * g + .0722 * b > .4)
    words.style.backgroundColor = color + Math.round(alpha * 255 / 100).toString(16).padStart(2, '0')
    words.style.fontSize = `${Math.max(12, settings.subtitle_size * .55)}px`
  }
  hook('settings', () => { f.set({style: myFace()}); overlay() })
  hook('caption', overlay)
  hook('status', () => { if (!status) return; const s = status.senses.face; f.set({asleep: status.body.asleep, hot: status.body.hot, look: s ? [Math.max(-1, Math.min(1, s.yaw / 28)), Math.max(-1, Math.min(1, -s.pitch / 22))] : [0, 0]}) })
  return h('div', {class: 'hero', role: 'img', 'aria-label': tr('로봇의 지금 표정')}, c, words)
}
const line = (title, hint, ...control) => h('div', {class: 'line'}, h('div', {class: 'what'}, h('b', {}, title), hint && h('small', {}, hint)), h('div', {class: 'set'}, ...control))
function toggle(key, title, hint) { const i = h('input', {type: 'checkbox', class: 'bt-switch', role: 'switch', 'aria-label': title, onchange: () => set({[key]: i.checked})}); hook('settings', () => i.checked = settings[key]); return line(title, hint, i) }
function range(key, title, min, max, unit = '', hint, scale = 1) {
  const out = h('output'), i = h('input', {type: 'range', class: 'bt-range', min, max, step: scale, 'aria-label': title, oninput: () => out.textContent = i.value + unit, onchange: () => set({[key]: +i.value})})
  hook('settings', () => { if (document.activeElement !== i || !i.matches(':active')) { i.value = settings[key]; out.textContent = Math.round(settings[key]) + unit } })
  return line(title, hint, i, out)
}
function pick(key, title, items, label, hint) {
  const s = h('select', {class: 'bt-field', 'aria-label': title, onchange: () => set({[key]: s.value})})
  hook('settings', () => { const list = [...items()]; if (settings[key] && !list.includes(settings[key])) list.push(settings[key]); if ([...s.options].map(o => o.value).join() !== list.join()) s.replaceChildren(...list.map(v => h('option', {value: v}, label(v)))); s.value = settings[key] })
  return line(title, hint, s)
}
function text(key, title, hint, read = v => v, write = v => v) { const i = h('input', {class: 'bt-field', 'aria-label': title, autocomplete: 'off', onchange: () => set({[key]: write(i.value)})}); hook('settings', () => { if (document.activeElement !== i) i.value = read(settings[key]) }); return line(title, hint, i) }
function tiles(key, items, body, cls = '') {
  const box = h('div', {class: 'tiles', role: 'group'}, items.map(v => h('button', {type: 'button', class: 'bt-item tile ' + cls, 'data-v': v, onclick: () => set({[key]: v})}, body(v), check())))
  hook('settings', () => { for (const b of box.children) b.setAttribute('aria-pressed', String(b.dataset.v === settings[key])) })
  return box
}
const faceTiles = () => tiles('face', choices.face || Object.keys(FACE), v => [face({style: v, still: true}), h('span', {}, FACE[v])])
const voiceTiles = () => tiles('voice', choices.voice || Object.keys(VOICE), v => [h('span', {}, VOICE[v][0]), h('small', {}, VOICE[v][1])], 'words')
function segments(key, items, label, title) { const box = h('div', {class: 'bt-segments', role: 'group', 'aria-label': title}, items.map(v => h('button', {type: 'button', 'data-v': v, onclick: () => set({[key]: v})}, label[v]))); hook('settings', () => { for (const b of box.children) b.setAttribute('aria-pressed', String(b.dataset.v === settings[key])) }); return box }
const chips = (list, label, key) => h('div', {class: 'chips'}, (list || []).map(v => h('button', {type: 'button', class: 'bt-chip', onclick: () => send({t: 'react', [key]: v})}, label[v] || v)))
const card = (...kids) => h('section', {class: 'card'}, ...kids)
const pad = (title, ...kids) => h('section', {class: 'card pad'}, title && h('h2', {}, title), ...kids)

function subtitleControls() {
  const color = h('input', {type: 'color', class: 'swatch', 'aria-label': tr('자막 배경색'), onchange: () => set({subtitle_background: color.value})})
  const size = range('subtitle_size', tr('자막 크기'), 16, 48)
  const background = line(tr('자막 배경색'), null, color)
  const opacity = range('subtitle_opacity', tr('배경 불투명도'), 0, 100, '%', tr('0%로 맞추면 글자만 보여요'), 5)
  hook('settings', () => {
    color.value = settings.subtitle_background || '#000000'
    size.hidden = background.hidden = opacity.hidden = !settings.subtitles
  })
  return card(toggle('subtitles', tr('자막 표시'), tr('폰에 내가 한 말과 로봇의 대답을 보여요')), size, background, opacity)
}

function voiceTrouble() {
  const box = h('div')
  hook('settings', () => box.replaceChildren(...(voices.trouble ? [h('div', {class: 'warn', style: 'margin:12px 0'}, h('p', {}, voices.trouble), h('div', {class: 'foot', style: 'margin-top:10px'}, h('a', {class: 'bt-button', href: 'https://elevenlabs.io/app/settings/api-keys', target: '_blank', rel: 'noreferrer'}, tr('키 설정 열기')), button(tr('다시 확인'), () => send({t: 'voice_check'}))))] : [])))
  return box
}
function voiceFinder() {
  let sex = '', sound, playing
  const box = h('div', {class: 'bt-stack', hidden: true}), list = h('div'), word = h('input', {type: 'search', class: 'bt-field', placeholder: tr('이름이나 느낌으로 찾기'), 'aria-label': tr('목소리 찾기'), onchange: () => look()})
  const look = () => { list.replaceChildren(h('p', {class: 'sub'}, tr('찾는 중이에요'))); send({t: 'voice_find', gender: sex, search: word.value}) }
  const hush = () => { sound?.pause(); if (playing) playing.textContent = tr('듣기'); playing = null }
  const hear = (b, url) => { const again = playing === b; hush(); if (again) return; sound = new Audio(url); playing = b; b.textContent = tr('멈춤'); sound.onended = hush; sound.play().catch(() => { hush(); toast(tr('미리 듣기를 틀지 못했어요')) }) }
  const sexes = h('div', {class: 'bt-segments', role: 'group', 'aria-label': tr('성별')}, [['', tr('전체')], ['female', SEX.female], ['male', SEX.male]].map(([v, name]) => h('button', {type: 'button', 'aria-pressed': String(v === ''), onclick: e => { sex = v; for (const b of sexes.children) b.setAttribute('aria-pressed', String(b === e.currentTarget)); look() }}, name)))
  hook('found', () => { hush(); list.replaceChildren(...(found.length ? found.map(v => line(v.name, [SEX[v.gender], AGE[v.age], USE[v.use], MODEL[v.model]?.split(' · ')[0]].filter(Boolean).join(' · '), v.preview && (() => { const b = button(tr('듣기'), () => hear(b, v.preview)); return b })(), button(tr('쓰기'), () => { hush(); send({t: 'voice_add', id: v.id, owner: v.owner, name: v.name}) }, 'bt-primary'))) : [h('p', {class: 'sub'}, tr('맞는 목소리가 없어요'))])) })
  box.append(h('div', {class: 'foot', style: 'flex-wrap:wrap'}, sexes, word), list)
  const open = button(tr('목소리 찾아보기'), () => { box.hidden = !box.hidden; open.setAttribute('aria-expanded', String(!box.hidden)); if (box.hidden) hush(); else look() })
  const why = h('small'), row = line(tr`${NATIVE} 목소리`, null, open)
  row.querySelector('.what').append(why)
  hook('settings', () => { const x = voices.items.find(x => x.id === settings.voice_id); why.textContent = x?.lang && x.lang !== LANG ? tr`지금 목소리는 다른 언어로 만들어서 ${NATIVE} 발음이 어색해요. 여기서 골라 보세요` : tr('대화에 어울리는 목소리부터 보여줘요. 들어 보고 고르세요') })
  let asked = settings.eleven_model
  hook('settings', () => { if (asked !== settings.eleven_model) { asked = settings.eleven_model; if (!box.hidden) look() } })
  return h('div', {class: 'keep'}, row, box)
}
function voiceDetail() {
  const only = (kind, node) => { hook('settings', () => node.hidden = settings.voice !== kind); return node }
  const list = () => voices.items.map(x => x.id)
  const eleven = pick('voice_id', tr('ElevenLabs 목소리'), list, v => { const x = voices.items.find(x => x.id === v); return x ? x.name + (x.lang && x.lang !== LANG ? ` · ${x.lang.toUpperCase()}` : '') : voices.items.length ? v : tr('키를 넣으면 고를 수 있어요') })
  const used = h('small'); hook('settings', () => used.textContent = tr`이번 달 ${voices.used.toLocaleString()}자`); eleven.querySelector('.what').append(used)
  const key = h('input', {type: 'password', 'data-1p-ignore': true, 'data-bwignore': true, 'data-lpignore': 'true', class: 'bt-field', placeholder: tr('API 키'), 'aria-label': tr('ElevenLabs API 키'), autocomplete: 'off'})
  return [only('supertonic', pick('super_voice', tr('목소리'), () => choices.super_voice || [], v => (v[0] === 'F' ? tr('여자 ') : tr('남자 ')) + v[1])), only('qwen', pick('qwen_voice', tr('목소리'), () => choices.qwen_voice || [], v => QWEN[v] || v, tr('메모리를 2.4GB쯤 써요. 처음 고르면 10초쯤 걸려요'))), only('elevenlabs', voiceTrouble()), only('elevenlabs', eleven), only('elevenlabs', voiceFinder()), only('elevenlabs', pick('eleven_model', tr('모델'), () => choices.eleven_model || [], v => MODEL[v] || v)),
    only('elevenlabs', line(tr('API 키'), choices.eleven ? tr('저장돼 있어요. 새로 넣으면 바뀌어요') : tr('이 Mac에만 저장해요'), key, button(tr('저장'), () => { send({t: 'eleven', key: key.value}); key.value = '' }))),
    range('speech_speed', tr('말하는 속도'), 70, 150, '%', tr('폰에 새 앱이 있어야 바뀌어요'), 5), range('voice_volume', tr('목소리 크기'), 0, 100, '%'), range('beep', tr('삐쀼 소리와 알림음'), 0, 100, '%', tr('0이면 꺼져요')), line(tr('들어보기'), null, button(tr('소리 내 보기'), () => send({t: 'beep'})))]
}
function personaBox() {
  const area = h('textarea', {class: 'bt-field', 'aria-label': tr('성격'), rows: 4, onchange: () => set({persona: area.value})})
  const box = h('div', {class: 'chips'}, Object.entries(PERSONA).map(([label, v]) => h('button', {type: 'button', class: 'bt-chip', 'data-p': v, onclick: () => { area.value = v; set({persona: v}) }}, label)))
  hook('settings', () => { if (document.activeElement !== area) area.value = tr(settings.persona || ''); for (const b of box.children) b.setAttribute('aria-pressed', String(b.dataset.p === tr(settings.persona))) })
  return [box, area]
}
const namesLine = () => text('names', tr('이름'), tr('쉼표로 5개까지. 맨 앞이 스스로 쓰는 이름이에요'), v => (v || []).join(', '), v => v.split(',').map(x => x.trim()).filter(Boolean))
function logBox(count, tall) {
  const box = h('div', {class: 'log' + (tall ? ' tall' : ''), 'aria-live': 'polite'})
  hook('log', () => {
    const list = count ? log.filter(x => x.who !== '오류').slice(-count) : log
    box.replaceChildren(...(list.length ? list.map(x => h('div', {class: 'say' + (x.who === '나' ? ' me' : x.who === '오류' ? ' bad' : '')}, x.text, h('small', {}, [x.at.slice(0, 5), x.first && tr`첫 글자 ${x.first}초`].filter(Boolean).join(' · ')))) : [h('p', {class: 'sub'}, tr('아직 나눈 말이 없어요.'))]))
    if (tall) box.scrollTop = 1e9
  })
  return box
}
function talkForm() { const i = h('input', {class: 'bt-field', placeholder: tr('글로 말 걸기'), 'aria-label': tr('글로 말 걸기'), autocomplete: 'off'}); return h('form', {class: 'form', onsubmit: e => { e.preventDefault(); if (i.value.trim()) { send({t: 'say', text: i.value}); i.value = '' } }}, i, h('button', {class: 'bt-button bt-primary'}, tr('보내기'))) }
const day = t => { const d = new Date(t * 1000), soon = d - Date.now() < 86400000; return new Intl.DateTimeFormat(LANG, soon ? {hour: 'numeric', minute: '2-digit'} : {month: 'short', day: 'numeric'}).format(d) }
const gauge = w => line(w.name, w.reset ? tr`${day(w.reset)}에 다시 채워져요` : null, h('progress', {class: 'bt-meter' + (w.left < 15 ? ' low' : ''), max: 100, value: w.left, 'aria-label': w.name}), h('output', {}, tr`${w.left}% 남음`))
function quotaBox(only) {
  const box = h('div', {class: 'bt-stack'}), key = h('input', {type: 'password', 'data-1p-ignore': true, 'data-bwignore': true, 'data-lpignore': 'true', class: 'bt-field', placeholder: tr('CLIProxy 관리 키'), 'aria-label': tr('CLIProxy 관리 키'), autocomplete: 'off'})
  let was = ''
  hook('quota', () => {
    const now = JSON.stringify(quotas); if (now === was) return
    was = now
    const list = quotas.filter(q => !only || q.id === only)
    box.replaceChildren(...(list.length ? list : only ? [] : [{title: tr('확인하는 중이에요…')}]).map(q => h('section', {class: 'card'},
      line(q.title, [q.model, q.note].filter(Boolean).join(' · ') || null, q.limit !== undefined && h('b', {}, tr`${q.left.toLocaleString()} / ${q.limit.toLocaleString()} 크레딧`), q.money !== undefined && h('b', {}, `$${q.money.toFixed(2)}`), q.spent !== undefined && h('span', {}, tr`이번 달 $${q.spent.toFixed(2)} 사용`), q.page && h('a', {class: 'bt-button', href: q.page, target: '_blank', rel: 'noreferrer'}, tr('사용량 보기'))),
      ...(q.windows || []).map(gauge),
      ...(q.accounts || []).flatMap(a => [line(a.name, a.windows.length ? null : tr('이 계정이 한 번 대답하면 보여요')), ...a.windows.map(gauge)]),
      ...(q.models && Object.keys(q.models).length ? [line(tr('최근 30일에 쓴 크레딧'), Object.entries(q.models).map(([m, n]) => `${m.replace('eleven_', '')} ${n.toLocaleString()}`).join(' · '))] : []),
      q.need === 'management' && line(tr('관리 키 넣기'), tr('CLIProxy 관리 화면에 들어갈 때 쓰는 비밀번호예요. 이 Mac에만 저장하고 남은 양을 볼 때만 써요'), key, button(tr('저장'), () => { send({t: 'quota_key', key: key.value}); key.value = '' })))))
  })
  return box
}
function quotaDots() { const box = h('span', {class: 'bt-row'}); hook('quota', () => box.replaceChildren(...quotas.filter(q => q.left_percent !== null && q.left_percent !== undefined).map(q => h('span', {class: 'dot ' + (q.left_percent < 15 ? 'off' : q.left_percent < 40 ? 'wait' : 'on')}, tr`${q.title} ${q.left_percent}%`)))); return box }
function stateDots() { const box = h('span', {class: 'bt-row'}); hook('status', () => { const b = status?.body; box.replaceChildren(h('span', {class: 'dot ' + (status?.phone ? 'on' : 'off')}, status?.phone ? tr('폰 연결됨') : tr('폰 끊김')), h('span', {class: 'dot ' + (['fault', 'absent'].includes(b?.state) ? 'off' : b?.state === 'standing' ? 'on' : '')}, (STATE[b?.state] || '-') + (b?.hot ? tr(' · 뜨거움') : '')))}); return box }
function standButtons() {
  const up = button(tr('세우기'), () => send({t: 'stand'}), 'bt-primary'), down = button(tr('눕히기'), () => send({t: 'lie'}))
  hook('status', () => {
    const state = status?.body.state, s = status?.space
    up.hidden = !['resting', 'lowering'].includes(state)
    up.disabled = !(status?.phone || status?.demo) || !!(s?.phase || s?.held || (s?.guard && !s.ready))
    down.hidden = !['rising', 'checking', 'standing'].includes(state)
  })
  return [up, down]
}
function noteLine() { const p = h('p', {class: 'warn'}); hook('status', () => { p.textContent = status?.body.note || ''; p.hidden = !p.textContent || (page === 'device' && status.body.state === 'absent' && setup?.arm.note === p.textContent) }); return p }

// 팔과 폰 연결. 첫 실행 안내와 기기 화면이 같이 쓴다.

function phoneBox() {
  const box = h('div', {class: 'bt-stack'})
  send({t: 'phones'})
  const again = setInterval(() => box.isConnected ? send({t: 'phones'}) : clearInterval(again), 4000)
  hook('setup', () => {
    if (!setup) return
    const p = setup.pairing
    if (p) return box.replaceChildren(h('p', {class: 'sub', style: 'text-align:center'}, p.ready ? tr('폰에도 같은 숫자가 보이나요?') : tr('폰에서 앱을 여는 중이에요. 잠시만요')), h('div', {class: 'code'}, p.code), h('div', {class: 'bt-row', style: 'justify-content:center'}, button(tr('아니요'), () => send({t: 'paired', ok: false})), h('button', {class: 'bt-button bt-primary', type: 'button', disabled: !p.ready, onclick: () => send({t: 'paired', ok: true})}, tr('네, 같아요'))))
    if (!phones) return box.replaceChildren(h('p', {class: 'sub'}, tr('폰을 찾는 중이에요…')))
    if (setup.phone && setup.wireless && !phones.length) return box.replaceChildren(line(tr('폰 연결됨'), tr('무선으로 연결됨')))
    if (!phones.length) return box.replaceChildren(h('b', {}, tr('USB로 연결된 폰이 없어요')), h('ol', {class: 'how sub'}, h('li', {}, tr('폰을 이 Mac에 USB로 꽂아 주세요')), h('li', {}, tr('폰 설정의 개발자 옵션에서 USB 디버깅을 켜 주세요')), h('li', {}, tr('폰에 뜨는 “USB 디버깅 허용”을 눌러 주세요'))))
    box.replaceChildren(...phones.map(x => { const mine = x.serial === setup.serial, on = setup.phone && x.serial === setup.linked
      const hint = !x.ready ? tr('폰 화면에서 USB 디버깅을 허용해 주세요') : !x.app ? tr('앱을 설치해야 해요')
        : mine && !on && setup.phone_asleep ? tr('USB는 연결됐어요. 폰 화면을 켜고 마주를 열어 주세요.')
        : mine ? (on ? tr('페어링됨 · 연결됨') : tr('페어링됨')) : on ? tr('연결됨 · 아직 확인하지 않음') : tr('연결할 수 있어요')
      return line(x.model, hint, x.ready && !x.app && button(tr('앱 설치'), () => { toast(tr('폰에 앱을 보내는 중이에요')); send({t: 'install', serial: x.serial}) }, 'bt-primary'), x.app && button(mine ? tr('다시 확인') : tr('페어링'), () => send({t: 'pair', serial: x.serial}), mine ? '' : 'bt-primary')) }))
  })
  return box
}
function armBox() {
  const box = h('div', {class: 'bt-stack'})
  let shown = ''
  const draw = () => {
    if (!setup) return
    const {cal, arm} = setup, state = status?.body.state || arm.state
    const key = JSON.stringify([cal.step, cal.saved, state, arm])
    if (cal.step === 'range') {
      if (shown !== key) box.replaceChildren(h('b', {}, tr('1번부터 4번까지 하나씩, 양쪽 끝까지 천천히 움직여 주세요')), h('p', {class: 'sub'}, tr('손으로 막힐 때까지만 밀고 억지로 밀지 마세요. 5번과 6번은 그대로 두세요.')), h('div', {class: 'bt-stack meters'}), h('div', {class: 'foot'}, button(tr('취소'), () => cal_('cancel')), h('span', {class: 'push'}), button(tr('저장'), () => cal_('finish'), 'bt-primary save')))
      const ok = cal.joints.every(j => j.span >= j.need)
      box.querySelector('.meters').replaceChildren(...cal.joints.map(j => h('div', {class: 'meter'}, h('span', {}, JOINT[j.name]), h('progress', {class: 'bt-meter', max: j.need, value: Math.min(j.span, j.need), 'aria-label': JOINT[j.name]}), h('output', {}, j.span >= j.need ? `✓ ${j.span}°` : `${j.span}° / ${j.need}°`))))
      box.querySelector('.save').disabled = !ok
      return shown = key
    }
    if (shown === key) return
    shown = key
    if (cal.step === 'center') return box.replaceChildren(h('div', {class: 'warn'}, tr('모터 힘이 빠졌어요. 폰과 팔을 손으로 받쳐 주세요.')), h('b', {}, tr('팔을 가운데 자세로 만들어 주세요')), h('ol', {class: 'how sub'}, h('li', {}, tr('1번부터 4번까지는 움직일 수 있는 폭의 한가운데쯤에 두기')), h('li', {}, tr('5번은 폰이 정면(사용자 쪽)을 보게 두기')), h('li', {}, tr('6번은 폰을 가로로, 충전 단자가 오른쪽이 되게 두기'))), h('div', {class: 'foot'}, button(tr('취소'), () => cal_('cancel')), h('span', {class: 'push'}), button(tr('이 자세로 정하기'), () => cal_('center'), 'bt-primary')))
    const fresh = () => button(tr('새로 하기'), () => ask(tr('캘리브레이션을 새로 할까요?'), tr('모터 힘을 빼고 관절을 손으로 끝까지 움직여요. 지금 값은 백업해 두고, 도중에 취소하면 되돌려요. 팔이 누워 있는지 먼저 확인해 주세요.'), tr('시작'), () => cal_('begin')))
    if (state === 'absent') {
      const choose = arm.boards.length > 1 || (!!arm.board && arm.boards.length > 0 && !arm.boards.some(b => b.key === arm.board))
      const title = arm.replies ? tr`USB 보드 감지 · 모터 응답 ${arm.replies.filter(Boolean).length}/6` : tr('팔을 쓸 수 없어요')
      return box.replaceChildren(
        line(title, arm.note || tr('팔 USB와 12V를 연결해 주세요'), button(tr('다시 찾기'), () => send({t: 'arm', do: 'connect'}), 'bt-primary')),
        arm.replies && h('div', {class: 'motor-replies'}, arm.replies.map((ok, i) => h('span', {class: 'dot ' + (ok === null ? '' : ok ? 'on' : 'off')}, Object.values(JOINT)[i], ' · ', ok === null ? tr('미확인') : ok ? tr('응답') : tr('응답 없음')))),
        choose && line(tr('어느 것이 팔인가요?'), tr('팔만 꽂아 두면 헷갈리지 않아요'), h('select', {class: 'bt-field', 'aria-label': tr('팔 USB'), onchange: e => { set({arm_board: e.target.value}); send({t: 'arm', do: 'connect'}) }}, h('option', {value: ''}, tr('골라 주세요')), arm.boards.map(b => h('option', {value: b.key, selected: b.key === arm.board}, b.port.replace('/dev/cu.', ''))))),
        cal.saved && arm.differs && line(tr('저장된 값 쓰기'), tr('모터의 값을 파일에 저장된 값으로 되돌려요'), button(tr('되돌리기'), () => send({t: 'arm', do: 'restore'}))),
        line(tr('캘리브레이션'), cal.saved ? tr('저장된 값이 있어요') : tr('아직 값이 없어요. 한 번은 해야 해요'), fresh()))
    }
    const fault = state === 'fault'
    box.replaceChildren(line(fault ? tr('멈춤') : tr('팔 연결됨'), tr`모터 6개 · ${STATE[state] || state}`, !fault && h('span', {class: 'dot on'}, tr('정상')), fault && button(tr('다시 연결'), () => send({t: 'arm', do: 'connect'}))), line(tr('캘리브레이션'), cal.step === 'done' ? tr('새 값을 저장했어요. 다음에 설 때 방향을 확인해요') : tr('저장된 값을 쓰고 있어요'), fresh()))
  }
  hook('setup', draw); hook('status', draw)
  return box
}
const cal_ = what => send({t: 'cal', do: what})
function ask(title, body, yes, run) { const d = h('dialog', {class: 'bt-dialog', onclose: () => d.remove()}, h('div', {class: 'bt-stack'}, h('h2', {}, title), h('p', {class: 'sub'}, body), h('div', {class: 'foot'}, h('span', {class: 'push'}), button(tr('닫기'), () => d.close()), button(yes, () => { d.close(); run() }, 'bt-primary')))); document.body.append(d); d.showModal() }

// AI 연결, 내려받은 모델, 권한

function llmBox() {
  const top = h('div', {class: 'line'}), kinds = h('div', {class: 'tiles', role: 'group', 'aria-label': tr('AI 서비스')}), url = h('input', {class: 'bt-field', type: 'url', placeholder: 'https://…/v1', 'aria-label': tr('API 주소'), oninput: () => {
    llmPick.url = url.value
    key.value = llmPick.key = llmPick.model = ''
    delete llmModels[llmPick.name]
    tell('llm')
  }})
  const kind = h('select', {class: 'bt-field', 'aria-label': tr('API 방식'), onchange: () => llmPick.kind = kind.value}, h('option', {value: 'openai'}, tr('OpenAI 방식')), h('option', {value: 'anthropic'}, tr('Anthropic 방식')))
  const key = h('input', {class: 'bt-field', type: 'password', 'data-1p-ignore': true, 'data-bwignore': true, 'data-lpignore': 'true', autocomplete: 'off', 'aria-label': tr('API 키'), oninput: () => llmPick.key = key.value}), kindRow = h('label', {class: 'label'}, tr('API 방식'), kind)
  const bad = h('p', {class: 'badmsg', role: 'alert'}), load = h('button', {class: 'bt-button bt-primary'}, tr('모델 불러오기')), find = h('input', {class: 'bt-field', type: 'search', style: 'padding-inline-start:12px', placeholder: tr('모델 찾기 또는 이름 직접 쓰기'), 'aria-label': tr('모델 찾기'), oninput: () => names()})
  const list = h('div', {class: 'list', role: 'group', 'aria-label': tr('모델')}), use = button(tr('이 모델로 쓰기'), () => { llmBusy = 'save'; llmBad = ''; send({t: 'llm_save', ...llmPick}); tell('llm'); tell('setup') }, 'bt-primary')
  const choose = pad(tr('모델'), find, list, h('div', {class: 'foot'}, h('span', {class: 'hint'}, tr('고른 모델에 한마디 시켜 보고, 되면 저장해요.')), h('span', {class: 'push'}), use))
  const load_ = () => { llmBusy = 'list'; llmBad = ''; send({t: 'llm_list', ...llmPick}); tell('llm') }
  const fields = () => { url.value = llmPick.url; kind.value = llmPick.kind; key.value = llmPick.key; find.value = '' }
  const open = x => { llmPick = {name: x.name, url: x.url, kind: x.kind, key: '', model: x.name === llm.active ? settings.model : ''}; llmBad = ''; fields(); if (!llmModels[x.name] && x.url && (x.key || x.name === 'local')) load_(); else tell('llm') }
  function names() {
    const all = llmModels[llmPick.name] || [], q = find.value.trim(), hit = all.filter(m => m.toLowerCase().includes(q.toLowerCase()))
    const rows = hit.map(m => [m, m]); if (q && !all.includes(q)) rows.push([q, tr`“${q}” 직접 쓰기`])
    if (!q && llmPick.model && !all.includes(llmPick.model)) rows.unshift([llmPick.model, llmPick.model])
    list.replaceChildren(...(rows.length ? rows.map(([v, t]) => h('button', {type: 'button', 'aria-pressed': String(v === llmPick.model), onclick: () => { llmPick.model = v; names() }}, t)) : [h('p', {class: 'sub', style: 'padding:8px 12px'}, tr('모델이 없어요. 위에 이름을 직접 적어 주세요.'))]))
    use.disabled = !llmPick.model || !!llmBusy
  }
  if (llmPick) fields()
  hook('llm', () => {
    if (!llm) return
    if (!llmPick) return open(llm.items.find(x => x.name === llm.active) || llm.items.find(x => x.name === 'anthropic'))
    const at = llm.items.find(x => x.name === llmPick.name), now = llm.items.find(x => x.name === llm.active)
    top.replaceChildren(h('div', {class: 'what'}, h('b', {}, settings.model || tr('모델 없음')), h('small', {}, tr`${now?.title || '-'}에 연결해 쓰는 중`)), h('span', {class: 'dot ' + (models.length ? 'on' : 'off')}, models.length ? tr('연결됨') : tr('연결 확인 안 됨')))
    kinds.replaceChildren(...llm.items.map(x => h('button', {type: 'button', class: 'bt-item tile words', 'aria-pressed': String(x.name === llmPick.name), onclick: () => open(x)}, h('span', {}, x.title), h('small', {}, x.name === llm.active ? tr('지금 쓰는 중') : x.key ? tr('키 저장됨') : x.name === 'local' ? tr('로컬 · 키 없이') : x.name === 'custom' ? tr('OpenAI 호환 API') : tr('키 필요')), check())))
    kindRow.hidden = !['custom', 'cliproxy'].includes(llmPick.name)
    key.placeholder = at.key ? tr('저장된 키를 써요') : llmPick.name === 'local' ? tr('없어도 돼요') : tr('API 키 붙여넣기')
    bad.textContent = llmBad; load.disabled = !!llmBusy; load.textContent = llmBusy === 'list' ? tr('불러오는 중…') : tr('모델 불러오기'); use.textContent = llmBusy === 'save' ? tr('확인하는 중…') : tr('이 모델로 쓰기')
    choose.hidden = !llmModels[llmPick.name]; if (!choose.hidden) names()
  })
  const web = h('p', {class: 'hint'}, tr('대화와 로봇 상태, 관련 기억을 이 주소로 보내요. 키는 Mac에 파일로 저장해요. 신뢰하는 서버의 주소인지 확인하세요.'))
  return [card(top), pad(tr('서비스'), kinds, h('form', {class: 'bt-stack', onsubmit: e => { e.preventDefault(); delete llmModels[llmPick.name]; load_() }}, h('label', {class: 'label'}, tr('API 주소'), url), kindRow, h('label', {class: 'label'}, tr('API 키'), key), web, bad, h('div', {class: 'foot'}, h('span', {class: 'push'}), load))), choose]
}
const size = n => n >= 1e9 ? (n / 1e9).toFixed(1) + ' GB' : Math.round(n / 1e6) + ' MB'
function modelPage() {
  const box = h('section', {class: 'card'}), sum = h('p', {class: 'sub'})
  hook('shelf', () => {
    if (!shelf) return box.replaceChildren(line(tr('살펴보는 중이에요…')))
    sum.textContent = tr`이 Mac에서 ${size(shelf.filter(m => m.have).reduce((a, m) => a + m.disk, 0))}를 쓰고 있어요. 받은 뒤에는 인터넷 없이 돌아가요.`
    box.replaceChildren(...shelf.map(m => {
      const act = m.busy ? [h('progress', {class: 'bt-meter', max: 1, value: m.part, 'aria-label': tr`${m.title} 받는 중`}), h('output', {}, Math.floor(m.part * 100) + '%'), button(tr('멈추기'), () => send({t: 'shelf', do: 'halt', name: m.name}))]
        : m.have ? [h('span', {class: 'dot on'}, tr('내려받음')), !m.used && button(tr('지우기'), () => ask(tr`${m.title} 모델을 지울까요?`, tr`${size(m.disk)}가 비어요. 다시 쓰려면 새로 받아야 해요. 이 Mac의 다른 프로그램도 같은 모델을 쓰고 있었다면 그쪽도 다시 받아야 해요.`, tr('지우기'), () => send({t: 'shelf', do: 'drop', name: m.name})))]
          : [button(tr('내려받기'), () => send({t: 'shelf', do: 'get', name: m.name}), m.used ? 'bt-primary' : '')]
      const row = line(m.title, m.error || `${m.job} · ${size(m.have ? m.disk : m.size)}`, ...act)
      if (m.used) row.querySelector('b').append(h('span', {class: 'tag'}, m.have ? tr('사용 중') : tr('필요해요')))
      return row
    }))
  })
  return [sum, box, h('p', {class: 'hint'}, tr('사용 중인 모델은 지울 수 없어요. 목소리와 귀에서 다른 것을 고른 다음 지워 주세요. 대화하는 AI는 AI 연결에서 골라요.'))]
}
function rightsPage() {
  const phone = h('section', {class: 'card'}), mac = h('section', {class: 'card'}), again = button(tr('다시 확인'), () => send({t: 'rights'}))
  send({t: 'rights'})
  const dot = (ok, extra) => h('span', {class: 'dot ' + (ok ? 'on' : extra ? '' : 'off')}, ok ? tr('허용됨') : extra ? tr('선택') : tr('꺼짐'))
  hook('rights', () => {
    if (!rights) return
    phone.replaceChildren(...(rights.phone.length ? [...rights.phone.map(r => line(r.title, r.hint, dot(r.ok, r.extra), button(tr('폰에서 열기'), () => { send({t: 'open_right', name: r.name}); toast(tr('폰에 설정 화면을 열었어요. 바꾼 다음 “로봇 화면으로”를 눌러 주세요')) }))), line(tr('설정을 다 바꿨으면'), null, button(tr('로봇 화면으로'), () => send({t: 'back_to_app'})))] : [line(tr('폰이 연결되지 않았어요'), tr('기기와 연결에서 폰을 먼저 연결해 주세요'), button(tr('열기'), () => go('device')))]))
    mac.replaceChildren(...rights.mac.map(r => line(r.title, r.hint, h('span', {class: 'dot ' + (r.ok ? 'on' : 'off')}, r.ok ? tr('준비됨') : tr('찾지 못함')))))
  })
  return [h('h2', {}, tr('로봇이 해도 되는 일')), card(toggle('allow_move', tr('말로 팔 움직이기'), tr('세우기, 눕히기, 고개 돌리기. 꺼도 얼굴은 따라가고, 폰을 2초 누르면 언제든 누워요')), toggle('allow_web', tr('인터넷에서 찾아보기')), toggle('allow_look', tr('카메라로 보기'), tr('“이게 뭐야?”라고 물으면 사진 한 장을 찍어 AI에게 보내요. 찍기 1초 전에 알려주고, 화면을 두드리면 취소돼요')), toggle('allow_change', tr('말로 이름과 얼굴, 목소리 바꾸기')), toggle('allow_tasks', tr('OpenCode에 작업 맡기기'), tr('시작과 허락은 늘 폰 화면에서 눌러야 해요'))), h('div', {class: 'top'}, h('h2', {style: 'margin-inline-end:auto'}, tr('폰')), again), phone, h('h2', {}, tr('이 Mac')), mac]
}

// 얼굴 만들기

const SLIDE = [['wide', tr('눈 너비'), .5, 1.6, .02], ['tall', tr('눈 높이'), .4, 1.7, .02], ['corner', tr('둥글기'), 0, .5, .01], ['gap', tr('눈 사이'), .8, 1.7, .02], ['tilt', tr('기울기'), -.35, .35, .01], ['pupil', tr('눈동자'), 0, .7, .02]]
const BROW = {none: tr('없음'), soft: tr('가늘게'), bold: tr('굵게')}, MOUTH = {none: tr('없음'), smile: tr('웃는 입'), flat: tr('일자'), cat: tr('고양이 입'), open: tr('동그란 입')}
// 그림 얼굴. 처음 보일 때 한 번만 불러온다.
const wardrobe = {}
async function loadPack({id, face: made, images}) {
  const art = {}
  await Promise.all(Object.entries(images).map(async ([k, url]) => { const i = new Image(); i.src = url; try { await i.decode(); art[k] = i } catch { } }))
  wardrobe[id] = {kind: made.kind, face: made, art}; tell('packs'); tell('settings')
}
function packStyle(id) { if (wardrobe[id]?.kind) return wardrobe[id]; if (!wardrobe[id]) { wardrobe[id] = {}; send({t: 'pack_get', id}) } return 'round' }
const b64 = async file => { const bytes = new Uint8Array(await file.arrayBuffer()); let s = ''; for (let i = 0; i < bytes.length; i += 32768) s += String.fromCharCode(...bytes.subarray(i, i + 32768)); return btoa(s) }
function packPad() {
  const grid = h('div', {class: 'tiles', role: 'group', 'aria-label': tr('그림 얼굴')}), tools = h('span', {class: 'bt-row'}), pick_ = h('input', {type: 'file', accept: '.zip,application/zip', hidden: true, onchange: async () => { const f = pick_.files[0]; pick_.value = ''; if (!f) return; if (f.size > 2e7) return toast(tr('zip은 20MB까지예요')); toast(tr('얼굴을 살펴보는 중이에요')); send({t: 'pack_add', data: await b64(f)}) }})
  hook('packs', () => { for (const f of faces.filter(f => grid.contains(f.canvas))) f.stop(); faces = faces.filter(f => !grid.contains(f.canvas))
    grid.replaceChildren(...packs.map(x => h('button', {type: 'button', class: 'bt-item tile', 'aria-pressed': String(settings.face === x.id), onclick: () => set({face: x.id})}, face({style: packStyle(x.id), still: true}), h('span', {}, x.name), x.author && h('small', {}, x.author), check()))) ; grid.hidden = !packs.length
    const now = packs.find(x => x.id === settings.face); tools.replaceChildren(...(now ? [button(tr('지우기'), () => ask(tr`${now.name} 얼굴을 지울까요?`, tr('이 Mac에서 지워요. 원본 zip은 그대로예요.'), tr('지우기'), () => send({t: 'pack_drop', id: now.id})))] : [])) })
  let was; hook('settings', () => { if (was !== settings.face) { was = settings.face; tell('packs') } })
  return pad(tr('그림 얼굴'), h('p', {class: 'sub'}, tr('그림을 담은 zip을 넣으면 내 얼굴이 돼요. 견본을 받아 그림만 바꿔 보세요. 폰에 새 앱이 있어야 보여요.')), grid,
    h('div', {class: 'foot', style: 'flex-wrap:wrap'}, button(tr('zip 넣기'), () => pick_.click(), 'bt-primary'), tools, h('span', {class: 'push'}), h('a', {class: 'bt-button', href: '/web/samples/eyes.zip', download: 'maju-face-eyes.zip'}, tr('눈 견본')), h('a', {class: 'bt-button', href: '/web/samples/full.zip', download: 'maju-face-full.zip'}, tr('화면 전체 견본')), h('a', {class: 'bt-button', href: LANG === 'ko' ? '/web/samples/guide.ko.html' : '/web/samples/guide.html', target: '_blank'}, tr('만드는 법'))), pick_)
}
function makerPad() {
  const box = h('div', {class: 'bt-stack'}), wrap = pad(tr('내 얼굴 만들기'), box)
  const save = () => { const {id, ...f} = drawing; send({t: 'face_save', id, face: f}); drawing = undefined; tell('maker') }
  const list = () => {
    const mine = settings.faces || [], code = h('input', {class: 'bt-field', placeholder: tr('받은 얼굴 코드 붙여넣기'), 'aria-label': tr('얼굴 코드'), value: faceCode, oninput: () => faceCode = code.value})
    box.replaceChildren(h('p', {class: 'sub'}, tr('눈과 입을 골라 나만의 얼굴을 만들어요. 표정과 눈 동작은 그대로 따라와요.')),
      mine.length > 0 && h('div', {class: 'tiles', role: 'group', 'aria-label': tr('내 얼굴')}, mine.map(f => h('button', {type: 'button', class: 'bt-item tile', 'aria-pressed': String(f.id === settings.face), onclick: () => set({face: f.id})}, face({style: f, still: true}), h('span', {}, f.name), check()))),
      h('div', {class: 'foot'}, button(tr('새 얼굴'), () => { drawing = {id: '', name: '', ...BLANK, pupil: .5, shine: true}; tell('maker') }, 'bt-primary'), myFace().id && [button(tr('고치기'), () => { drawing = {...myFace()}; tell('maker') }), button(tr('코드 복사'), () => { const {id, ...f} = myFace(); copy(JSON.stringify(f)) }), button(tr('지우기'), () => { const f = myFace(); ask(tr`${f.name} 얼굴을 지울까요?`, tr('지우면 되돌릴 수 없어요. 남기고 싶으면 먼저 코드를 복사해 두세요.'), tr('지우기'), () => send({t: 'face_drop', id: f.id})) })]),
      h('form', {class: 'form', onsubmit: e => { e.preventDefault(); if (faceCode.trim()) send({t: 'face_read', code: faceCode}) }}, code, h('button', {class: 'bt-button'}, tr('불러오기'))))
  }
  const edit = () => {
    const c = face({style: drawing}), f = faces.at(-1), change = (k, v) => { drawing = {...drawing, [k]: v}; f.set({style: drawing}) }
    const name = h('input', {class: 'bt-field', maxLength: 20, value: drawing.name, 'aria-label': tr('얼굴 이름'), placeholder: tr('얼굴 이름'), oninput: () => { drawing.name = name.value; done.disabled = !name.value.trim() }}), done = button(tr('저장하고 쓰기'), save, 'bt-primary')
    const color = (k, t) => line(t, null, h('input', {type: 'color', class: 'swatch', value: drawing[k], 'aria-label': t, oninput: e => change(k, e.target.value)}))
    const flag = (k, t) => line(t, null, h('input', {type: 'checkbox', class: 'bt-switch', role: 'switch', checked: drawing[k], 'aria-label': t, onchange: e => change(k, e.target.checked)}))
    const choose = (k, t, items) => line(t, null, h('select', {class: 'bt-field', 'aria-label': t, onchange: e => change(k, e.target.value)}, Object.entries(items).map(([v, n]) => h('option', {value: v, selected: v === drawing[k]}, n))))
    done.disabled = !drawing.name.trim()
    box.replaceChildren(h('div', {class: 'hero', role: 'img', 'aria-label': tr('만드는 얼굴')}, c), h('div', {class: 'chips'}, ['neutral', 'happy', 'angry', 'sad', 'surprised', 'sleepy'].map(m => h('button', {type: 'button', class: 'bt-chip', onclick: () => f.feel(m, 4000)}, MOOD[m]))), name,
      h('div', {class: 'maker'}, color('color', tr('눈 색')), color('dark', tr('눈동자 색')), SLIDE.map(([k, t, min, max, step]) => line(t, null, h('input', {type: 'range', class: 'bt-range', min, max, step, value: drawing[k], 'aria-label': t, oninput: e => change(k, +e.target.value)}))), choose('brow', tr('눈썹'), BROW), choose('mouth', tr('입'), MOUTH), flag('shine', tr('눈동자 빛')), flag('cheeks', tr('볼터치'))),
      h('div', {class: 'foot'}, button(tr('그만두기'), () => { drawing = undefined; tell('maker') }, 'bt-quiet'), h('span', {class: 'push'}), done))
  }
  const draw = () => { for (const f of faces.filter(f => box.contains(f.canvas))) f.stop(); faces = faces.filter(f => !box.contains(f.canvas)); drawing ? edit() : list() }
  let last
  hook('maker', draw)
  hook('settings', () => { const now = JSON.stringify([settings.faces, settings.face]); if (now !== last && !drawing) draw(); last = now })
  return wrap
}

// 작업 알림판

const JOB = {work: tr('작업 중'), wait: tr('허락 기다림'), done: tr('끝남'), failed: tr('실패')}
const spent = s => s < 60 ? tr('방금') : s < 3600 ? tr`${Math.floor(s / 60)}분` : tr`${Math.floor(s / 3600)}시간`
function boardPad() {
  const rows = h('div'), hooks_ = h('div')
  hook('board', () => rows.replaceChildren(...(jobs.length ? [...jobs.map(j => line(j.project, [BRAIN[j.agent][0], j.what].filter(Boolean).join(' · '), h('span', {class: 'dot ' + (j.state === 'done' ? 'on' : j.state === 'failed' ? 'off' : j.state === 'wait' ? 'wait' : '')}, `${JOB[j.state]} · ${spent(j.ago)}`))), jobs.some(j => ['done', 'failed'].includes(j.state)) && h('div', {class: 'foot'}, h('span', {class: 'push'}), button(tr('끝난 것 치우기'), () => send({t: 'board_clear'})))].filter(Boolean) : [h('p', {class: 'sub'}, tr('지금 하는 일이 없어요.'))])))
  hook('agents', () => { if (agents?.hooks) hooks_.replaceChildren(...['claude', 'codex'].filter(a => agents.here[a]).map(a => { const i = h('input', {type: 'checkbox', class: 'bt-switch', role: 'switch', checked: agents.hooks[a], 'aria-label': BRAIN[a][0], onchange: () => send({t: 'hook', agent: a, on: i.checked})}); return line(BRAIN[a][0], a === 'codex' ? tr('켠 다음 Codex에서 /hooks를 열어 한 번 허락해 주세요') : tr('~/.claude/settings.json에 알림을 더해요. 원래 설정은 백업해 둬요'), i) }), agents.here.opencode && toggle('board_opencode', 'OpenCode', tr('설정을 바꾸지 않고 소식만 들어요'))) })
  return h('div', {class: 'bt-stack'}, h('h2', {}, tr('작업 알림판')), h('p', {class: 'sub'}, tr('이 Mac의 에이전트가 일하는 중인지, 허락을 기다리는지, 끝났는지 폰 위쪽에 보여줘요. 토큰은 쓰지 않아요.')), card(toggle('board', tr('폰에 보여주기'), tr('허락이 필요하거나 20초 넘게 걸린 일이 끝나면 몸짓으로도 알려요')), toggle('board_say', tr('소리 내어 알리기'))), h('section', {class: 'card'}, hooks_), pad(null, rows))
}

// 처음에 고르는 것: 대답할 AI와 음성 모델

const thinks = () => (settings.brain || 'builtin') !== 'builtin' || !!(llm?.active && settings.model)
function thinkerBox() {
  const box = h('div', {class: 'bt-stack'}), more = h('div', {class: 'bt-stack'})
  let own = false
  send({t: 'nearby'})
  const draw = () => {
    if (!near) return box.replaceChildren(h('p', {class: 'sub'}, tr('이 Mac에서 쓸 수 있는 AI를 찾는 중이에요…')))
    const now = settings.brain || 'builtin', pickLlm = name => { own = true; set({brain: 'builtin'}); llmPick = undefined; const x = llm.items.find(i => i.name === name); llmPick = {name: x.name, url: x.url, kind: x.kind, key: '', model: ''}; send({t: 'llm_list', ...llmPick}); llmBusy = 'list'; paint() }
    const tile = (on, title, hint, run) => h('button', {type: 'button', class: 'bt-item tile words', 'aria-pressed': String(on), onclick: run}, h('span', {}, title), h('small', {}, hint), check())
    box.replaceChildren(near.length > 0 && h('p', {class: 'sub'}, tr('이 Mac에서 찾았어요. 하나를 고르면 바로 쓸 수 있어요.')), h('div', {class: 'tiles', role: 'group', 'aria-label': tr('대답하는 AI')},
      near.map(n => n.kind === 'agent' ? tile(now === n.name, BRAIN[n.name][0], tr('지금 로그인된 그대로 · 토큰을 더 써요'), () => { own = false; set({brain: n.name}); paint() }) : tile(now === 'builtin' && !!settings.model && llm?.active === n.name, llm?.items.find(i => i.name === n.name)?.title || n.name, tr('가볍고 빠름 · 모델을 골라요'), () => pickLlm(n.name))),
      tile(now === 'builtin' && (own || !!llm?.active && !!settings.model) && !near.some(n => n.name === llm?.active), tr('API 키 넣기'), tr('Anthropic, OpenAI, Gemini 등'), () => { own = true; set({brain: 'builtin'}); paint() })))
  }
  const paint = () => { draw(); more.replaceChildren(...(own ? llmBox() : [])) }
  hook('nearby', draw); hook('settings', draw); hook('llm', draw)
  return [h('section', {class: 'card pad'}, box), more]
}
const EAR = {full: ['asr-1.7b'], light: ['asr-0.6b']}
const has = n => !!shelf?.find(m => m.name === n)?.have, coming = n => !!shelf?.find(m => m.name === n)?.busy
const hears = () => has('asr-1.7b') || coming('asr-1.7b') || (settings.auto_listen === false && (has('asr-0.6b') || coming('asr-0.6b')))
function earBox() {
  const tiles_ = h('div', {class: 'tiles', role: 'group', 'aria-label': tr('음성 모델')}), list = h('div')
  const take = (names, values) => { set(values); for (const n of [...names, 'supertonic']) if (!has(n) && !coming(n)) send({t: 'shelf', do: 'get', name: n}); set({voice: 'supertonic'}) }
  const draw = () => {
    if (!shelf) return
    const sum = names => size(shelf.filter(m => [...names, 'supertonic'].includes(m.name) && !m.have).reduce((a, m) => a + m.size, 0)), left = names => [...names, 'supertonic'].every(has) ? tr('이미 받아 뒀어요') : tr`${sum(names)} 받기`
    const tile = (on, title, hint, foot, run) => h('button', {type: 'button', class: 'bt-item tile words', 'aria-pressed': String(on), onclick: run}, h('span', {}, title), h('small', {}, hint), h('small', {}, foot), check())
    tiles_.replaceChildren(tile(settings.auto_listen && (has('asr-1.7b') || coming('asr-1.7b')), tr('이름 부르기 (추천)'), tr('이름을 부르면 대답해요'), left(EAR.full), () => take(EAR.full, {auto_listen: true, stt: 'local-1.7b'})),
      tile(!settings.auto_listen && (has('asr-0.6b') || coming('asr-0.6b')), tr('가볍게'), tr('폰 화면을 두드리고 말해요'), left(EAR.light), () => take(EAR.light, {auto_listen: false, stt: 'local-0.6b'})))
    list.replaceChildren(...shelf.filter(m => m.busy || m.error).map(m => line(m.title, m.error || m.job, ...(m.busy ? [h('progress', {class: 'bt-meter', max: 1, value: m.part, 'aria-label': tr`${m.title} 받는 중`}), h('output', {}, Math.floor(m.part * 100) + '%'), button(tr('멈추기'), () => send({t: 'shelf', do: 'halt', name: m.name}))] : [button(tr('다시 받기'), () => send({t: 'shelf', do: 'get', name: m.name}))]))))
  }
  hook('shelf', draw); hook('settings', draw)
  return [pad(null, tiles_, list, h('p', {class: 'hint'}, tr('받은 뒤에는 말소리가 이 Mac 밖으로 나가지 않아요. 받는 동안 다음으로 넘어가도 돼요.')))]
}
function missing() {
  const box = h('section', {class: 'card'})
  const draw = () => { const ai = !thinks(), ear = shelf && !hears() && settings.stt !== 'elevenlabs'; box.hidden = !setup?.onboarded || !(ai || ear); box.replaceChildren(...[ai && line(tr('대답할 AI를 골라 주세요'), tr('아직 정하지 않아서 말을 걸어도 대답할 수 없어요'), button(tr('고르기'), () => { step = STEPS.findIndex(s => s.id === 'ai'); show() }, 'bt-primary')), ear && line(tr('음성 모델을 받을까요?'), tr('받아야 로봇이 말을 알아들어요'), button(tr('보기'), () => { step = STEPS.findIndex(s => s.id === 'ear'); show() }, 'bt-primary'))].filter(Boolean)) }
  hook('shelf', draw); hook('settings', draw); hook('setup', draw); hook('llm', draw)
  return box
}

// 토큰 사용량

let spendKind = 'all'
const SOUND = ['#8b5cf6', '#0ea5a5', '#d9468f', '#3b82f6', '#22a565', '#ef6a3a', '#7c8798'], soundInk = i => SOUND[Math.min(i, SOUND.length - 1)], voiceName = m => m.startsWith('scribe') ? tr`음성인식 ${m}` : m.replace('eleven_', '')
const INK = ['#e8a200', '#3b82f6', '#22a565', '#d9468f', '#8b5cf6', '#0ea5a5', '#ef6a3a', '#7c8798']
const SPAN = {minute: tr('분별'), hour: tr('시간별'), day: tr('일별')}, PAST = {minute: tr('최근 60분'), hour: tr('최근 24시간'), day: tr('최근 30일')}
const WHO = {builtin: tr('기본 대화'), task: tr('맡긴 일')}
const MAY = {say: tr('소리 내어 말하기'), screen: tr('폰에 화면 띄우고 답 받기'), move: tr('표정 짓고 고개 움직이기'), look: tr('사진 찍기. 찍을 때마다 폰에서 허락을 물어요'), listen: tr('나눈 대화 읽기'), internet: tr('인터넷에 연결하기'), change: tr('원래 기능을 바꾸기'), inside: tr('로봇 안에서 무엇이든 하기')}
const SPOT = {heard: tr('들은 말'), context: tr('AI에게 알려주는 상황'), answer: tr('대답'), speech: tr('읽는 글'), voice: tr('목소리'), listen: tr('받아쓰기')}
const spot = c => SPOT[c] || c.replace('tool:', '')
function plugView() {
  const p = plugPages.find(p => 'plugin-' + p.id === page), box = h('div', {class: 'bt-stack'})
  const talk = (name, data) => new Promise(done => { const key = ++asked; waiting[key] = done; send({t: 'plugin_say', id: p.id, name, data, ask: key}) })
  import(`/plugin/${p.id}/${p.file}?v=${encodeURIComponent(p.version)}`).then(m => m.default(box, {h, button, line, card, pad, toast, ask: talk, language: LANG})).catch(e => box.replaceChildren(h('p', {class: 'badmsg'}, String(e))))
  return [box]
}
const RUN = {on: tr('켜짐'), starting: tr('켜는 중'), failed: tr('자꾸 꺼져서 멈췄어요'), off: tr('꺼짐')}
function pluginPage() {
  const list = h('div', {class: 'bt-stack'}), file = h('input', {type: 'file', accept: '.zip,application/zip', hidden: true, onchange: async () => { const f = file.files[0]; file.value = ''; if (!f) return; if (f.size > 2e7) return toast(tr('zip은 20MB까지예요')); send({t: 'plugin_add', data: await b64(f)}) }})
  const folder = h('input', {class: 'bt-field', placeholder: '/Users/…/my-plugin', 'aria-label': tr('플러그인 폴더')}), opened = new Set()
  const allow = p => ask(tr`${p.name} 플러그인을 켤까요?`, h('div', {class: 'bt-stack'}, p.way === 'inside' && h('span', {class: 'warn'}, h('b', {}, tr('이 플러그인은 막는 것 없이 돌아요. ')), tr('이 Mac의 내 파일, API 키, 기억, 나눈 대화를 모두 볼 수 있고 팔의 안전장치까지 바꿀 수 있어요. 코드를 직접 봤거나 만든 사람을 믿을 때만 켜세요.')), h('span', {}, p.author ? tr`${p.author}에서 만들었어요. 믿을 수 있는 곳에서 받은 것만 켜세요.` : tr('만든 사람이 적혀 있지 않아요. 믿을 수 있는 곳에서 받은 것만 켜세요.')), p.way !== 'inside' && (p.permissions.length ? h('ul', {class: 'how', style: 'margin:0;padding-inline-start:20px'}, p.permissions.map(x => h('li', {}, MAY[x] + (x === 'change' ? ': ' + p.changes.map(spot).join(', ') : '')))) : h('span', {}, tr('따로 바라는 권한이 없어요.'))), p.permissions.includes('listen') && p.permissions.includes('internet') && h('span', {class: 'warn'}, tr('대화를 읽고 인터넷에도 연결해서, 나눈 말을 밖으로 보낼 수 있어요.')), h('span', {}, p.way === 'inside' ? tr('끄면 바꾼 기능이 원래대로 돌아와요.') : tr('이 플러그인은 별도 프로세스에서 실행돼요. 허용한 정보와 직접 입력한 값을 읽을 수 있어요.'))), tr('허락하고 켜기'), () => send({t: 'plugin_turn', id: p.id, on: true, granted: p.permissions}))
  const input = (p, f) => { const put = v => send({t: 'plugin_set', id: p.id, values: {[f.key]: v}}), v = p.values[f.key], base = {class: 'bt-field', 'aria-label': f.label}
    if (f.type === 'switch') return h('input', {type: 'checkbox', class: 'bt-switch', role: 'switch', checked: v, 'aria-label': f.label, onchange: e => put(e.target.checked)})
    if (f.type === 'choice') return h('select', {...base, onchange: e => put(e.target.value)}, f.options.map(o => h('option', {value: o, selected: o === v}, o)))
    if (f.type === 'number') return h('input', {...base, type: 'number', step: 'any', value: v, onchange: e => e.target.value !== '' && put(+e.target.value)})
    if (f.type === 'secret') return h('input', {...base, class: 'bt-field', type: 'password', autocomplete: 'off', 'data-1p-ignore': true, 'data-bwignore': true, 'data-lpignore': 'true', placeholder: v ? tr('저장돼 있어요') : tr('붙여넣기'), onchange: e => { put(e.target.value); e.target.value = '' }})
    return h('input', {...base, value: v, onchange: e => put(e.target.value)}) }
  const one = p => { const more = h('details', {open: opened.has(p.id), ontoggle: e => opened[e.target.open ? 'add' : 'delete'](p.id)}, h('summary', {}, tr('자세히')),
      h('div', {class: 'bt-stack', style: 'padding-top:12px'}, p.permissions.length > 0 && h('small', {class: 'hint'}, tr('할 수 있는 일') + ': ' + p.permissions.map(x => MAY[x]).join(', ')), p.tools.length > 0 && h('small', {class: 'hint'}, tr('AI가 쓰는 기능') + ': ' + p.tools.map(t => t.name).join(', ')),
        p.source && h('small', {class: 'hint'}, p.source), p.log.length > 0 && h('pre', {class: 'snippet', style: 'max-height:220px;overflow:auto'}, p.log.join('\n')),
        h('div', {class: 'foot'}, p.source && button(tr('폴더 다시 읽기'), () => send({t: 'plugin_reload', id: p.id})), h('span', {class: 'push'}), button(tr('빼기'), () => ask(tr`${p.name} 플러그인을 뺄까요?`, tr('설정과 플러그인이 모아 둔 데이터도 함께 지워요.'), tr('빼기'), () => send({t: 'plugin_drop', id: p.id}))))))
    return h('section', {class: 'card', 'data-id': p.id}, line(p.name, `${p.description} · ${p.version}${p.author ? ' · ' + p.author : ''}`, p.way === 'inside' && h('span', {class: 'tag'}, tr('자유')), h('span', {class: 'dot ' + ({on: 'on', failed: 'off', starting: 'wait'}[p.state] || '')}, p.asks && !p.on ? tr('허락 필요') : RUN[p.state]), h('input', {type: 'checkbox', class: 'bt-switch', role: 'switch', checked: p.on, 'aria-label': p.name, onchange: e => { if (!e.target.checked) return send({t: 'plugin_turn', id: p.id, on: false}); e.target.checked = false; allow(p) }})),
      p.why && h('div', {class: 'line'}, h('span', {class: 'warn'}, p.why)), ...p.settings.map(f => line(f.label, f.hint || null, input(p, f))), h('div', {class: 'line keep'}, more)) }
  hook('plugins', () => { if (!plugs) return; if (list.contains(document.activeElement) && document.activeElement.matches('input.bt-field,select')) return; list.replaceChildren(...(plugs.length ? plugs.map(one) : [h('section', {class: 'card'}, h('p', {class: 'sub', style: 'padding:14px 0'}, tr('아직 플러그인이 없어요. 견본을 받아 넣어 보세요.')))])) })
  send({t: 'plugins'}); const again = setInterval(() => list.isConnected ? opened.size && send({t: 'plugins'}) : clearInterval(again), 3000)
  return [pad(tr('플러그인 넣기'), h('p', {class: 'sub'}, tr('다른 사람이 만든 기능을 zip으로 넣어요. 로봇을 다시 켜지 않아도 바로 쓰고 바로 뺄 수 있어요.')), h('div', {class: 'foot', style: 'flex-wrap:wrap'}, button(tr('zip 넣기'), () => file.click(), 'bt-primary'), h('span', {class: 'push'}), h('a', {class: 'bt-button', href: '/web/samples/dice.zip', download: 'dice.zip'}, tr('주사위 견본')), h('a', {class: 'bt-button', href: '/web/samples/focus.zip', download: 'focus.zip'}, tr('집중 타이머 견본')), h('a', {class: 'bt-button', href: '/web/samples/pronounce.zip', download: 'pronounce.zip'}, tr('기능 바꾸기 견본')), h('a', {class: 'bt-button', href: '/web/samples/lab.zip', download: 'lab.zip'}, tr('자유 플러그인 견본')), h('a', {class: 'bt-button', href: LANG === 'ko' ? '/web/samples/plugins.ko.html' : '/web/samples/plugins.html', target: '_blank'}, tr('만드는 법'))), file), list,
    pad(tr('개발하는 폴더 연결하기'), h('p', {class: 'sub'}, tr('만들고 있는 폴더를 그대로 넣어요. 코드를 고친 다음 자세히에서 폴더 다시 읽기를 누르세요.')), h('form', {class: 'form', onsubmit: e => { e.preventDefault(); if (folder.value.trim()) send({t: 'plugin_link', folder: folder.value}) }}, folder, h('button', {class: 'bt-button'}, tr('연결'))))]
}
function quietHours() {
  const field = (key, label) => {
    const input = h('input', {class: 'bt-field', type: 'time', required: true, 'aria-label': label, onchange: () => {
      if (input.value && input.validity.valid) set({[key]: input.value})
      else input.value = settings[key]
    }})
    hook('settings', () => { if (document.activeElement !== input) input.value = settings[key] })
    return h('label', {class: 'bt-row'}, label, input)
  }
  const summary = h('small', {class: 'hint', role: 'status'})
  const times = h('div', {class: 'quiet-times'}, field('quiet_start', tr('시작 시간')), field('quiet_end', tr('종료 시간')), summary)
  const draw = () => {
    times.hidden = !settings.quiet_hours
    const {quiet_start: start, quiet_end: end} = settings
    const caption = start === end ? tr('시작과 종료가 같으면 적용되지 않아요.')
      : [tr`Mac 시간 ${start}~${end}`, status?.quiet && tr('지금은 먼저 말하지 않아요.')].filter(Boolean).join(' · ')
    if (summary.textContent !== caption) summary.textContent = caption
  }
  hook('settings', draw); hook('status', draw)
  return card(toggle('quiet_hours', tr('먼저 말하지 않는 시간'), tr('자동 인사, 졸음 알림, 작업 알림판 읽기를 쉬어요. 직접 요청한 답변과 타이머, 폰 효과음은 그대로예요.')), times)
}

function memoryPage() {
  const reset = button(tr('방향 초기화'), () => ask(tr('사람을 찾는 방향을 초기화할까요?'), tr('대화에서 저장한 기억은 그대로 남아요.'), tr('방향 초기화'), () => send({t: 'directions_clear'})))
  const summary = h('span', {class: 'hint'})
  const sides = {front: tr('정면'), left: tr('로봇의 왼쪽'), right: tr('로봇의 오른쪽')}
  const renderDirection = () => {
    reset.disabled = !status?.body.directions
    const d = status?.direction_summary
    const text = !settings.learn_directions ? tr('방향 학습을 껐어요. 기존 기록은 남아 있어요.')
      : !settings.memory || !settings.follow ? tr('알아서 기억하기와 얼굴 따라오기를 켜면 학습해요.')
      : !d ? tr('확인하는 중…')
      : [d.recent && tr`최근 5분: ${sides[d.recent]}`, d.frequent && tr`자주 본 쪽: ${sides[d.frequent]}`].filter(Boolean).join(' · ') || tr('아직 먼저 살펴볼 방향이 없어요.')
    if (summary.textContent !== text) summary.textContent = text
  }
  hook('settings', renderDirection); hook('status', renderDirection)
  const list = h('section', {class: 'card'}), count = h('p', {class: 'sub'}), word = h('input', {type: 'search', class: 'bt-field', style: 'padding-inline-start:12px', placeholder: tr('기억 찾기'), 'aria-label': tr('기억 찾기'), oninput: () => draw()})
  const fresh = h('input', {class: 'bt-field', maxLength: 160, placeholder: tr('예: 커피는 디카페인만 마신다'), 'aria-label': tr('새 기억')}), due = h('input', {class: 'bt-field', type: 'date', 'aria-label': tr('날짜(약속일 때만)')})
  const when = d => new Intl.DateTimeFormat(LANG, {month: 'long', day: 'numeric', weekday: 'short'}).format(new Date(d + 'T00:00'))
  const draw = () => {
    if (!notes) return list.replaceChildren(line(tr('불러오는 중…')))
    if (list.contains(document.activeElement)) return
    const q = word.value.trim().toLowerCase(), hit = notes.filter(n => n.text.toLowerCase().includes(q))
    count.textContent = notes.length ? tr`${notes.length}개를 기억하고 있어요` : ''
    word.hidden = notes.length < 6; wipe.hidden = !notes.length
    list.replaceChildren(...(hit.length ? hit.map(n => { const i = h('input', {class: 'bt-field', maxLength: 160, value: n.text, style: 'width:100%', 'aria-label': tr('기억'), onchange: () => { const text = i.value.trim(); i.blur(); if (text) send({t: 'memory_put', id: n.id, text, due: n.due}); else { i.value = n.text } }})
      return h('div', {class: 'line'}, h('div', {class: 'what', style: 'flex-basis:260px'}, i, h('small', {style: 'margin-top:4px'}, n.due ? tr`${when(n.due)} · 지나면 저절로 지워요` : new Date(n.changed * 1000).toLocaleDateString(LANG))), h('div', {class: 'set'}, button(tr('지우기'), () => send({t: 'memory_drop', id: n.id})))) }) : [h('p', {class: 'sub', style: 'padding:14px 0'}, notes.length ? tr('맞는 기억이 없어요') : tr('아직 기억이 없어요. 대화하면서 하나씩 쌓여요.'))]))
  }
  const wipe = button(tr('모두 지우기'), () => ask(tr('기억을 모두 지울까요?'), tr('사람을 찾는 방향도 초기화돼요. 지우면 되돌릴 수 없어요.'), tr('모두 지우기'), () => send({t: 'memory_clear'})))
  hook('memory', draw); send({t: 'memory'})
  return [card(toggle('memory', tr('알아서 기억하기'), tr('대화에서 앞으로도 쓸모 있는 것만 짧게 적어요. 적을 때 폰 위쪽에 잠깐 보여주고, 그걸 누르면 바로 지워요')),
      toggle('learn_directions', tr('사람을 찾는 방향'), tr('알아서 기억하기와 얼굴 따라오기가 켜져 있으면 마지막으로 본 곳과 자주 본 쪽을 먼저 살펴요. 방향 기록은 이 Mac에만 남고 AI에 보내지 않아요.')),
      h('div', {class: 'line'}, summary, reset)),
    pad(tr('직접 적기'), h('form', {class: 'form', onsubmit: e => { e.preventDefault(); if (!fresh.value.trim()) return; send({t: 'memory_put', text: fresh.value, due: due.value}); fresh.value = due.value = '' }}, fresh, due, h('button', {class: 'bt-button bt-primary'}, tr('기억하기')))),
    h('div', {class: 'foot'}, count, h('span', {class: 'push'}), wipe), word, list,
    h('p', {class: 'hint'}, tr('기억은 이 Mac에 저장하고 대화에 필요한 내용을 지금 고른 AI에 보내요. AI를 바꿔도 기억은 남아요. 비밀번호나 카드 번호는 말하거나 적지 마세요.'))]
}
function usagePage() {
  const units = h('div', {class: 'bt-segments', role: 'group', 'aria-label': tr('단위')}, Object.entries(SPAN).map(([k, v]) => h('button', {type: 'button', 'data-v': k, onclick: () => { spendUnit = k; look() }}, v)))
  const big = h('h2', {}), sub = h('p', {class: 'sub'}), bars = h('div', {class: 'spend', role: 'img'}), ends = h('div', {class: 'ends hint'}), body = h('tbody'), about = h('p', {class: 'hint'}, tr('캐시 입력은 앞에서 보낸 내용을 다시 쓴 것이라 보통 훨씬 싸요. 에이전트는 한 번 대답할 때 여러 번 생각해서 숫자가 클 수 있어요. 횟수를 세는 방식은 에이전트마다 달라요.')), legend = h('p', {class: 'hint'}, tr('막대 아래쪽은 AI 토큰, 위쪽은 ElevenLabs 크레딧이에요. 단위가 달라서 높이는 서로 비교할 수 없어요. 막대에 마우스를 올리면 숫자가 나와요.'))
  const kinds = h('div', {class: 'bt-segments', role: 'group', 'aria-label': tr('볼 것')}, [['all', tr('같이')], ['ai', tr('AI 토큰')], ['voice', 'ElevenLabs']].map(([k, v]) => h('button', {type: 'button', 'data-v': k, onclick: () => { spendKind = k; tell('usage') }}, v)))
  const look = () => { for (const b of units.children) b.setAttribute('aria-pressed', String(b.dataset.v === spendUnit)); send({t: 'usage', unit: spendUnit}) }
  hook('usage', () => {
    if (!spend || spend.unit !== spendUnit) return
    const any = Object.keys(spend.credits).length > 0, kind = any ? spendKind : 'ai', rows = kind === 'voice' ? [] : spend.models
    kinds.hidden = !any; for (const b of kinds.children) b.setAttribute('aria-pressed', String(b.dataset.v === kind))
    const heard = kind === 'ai' ? [] : Object.keys(spend.credits), rich = b => Object.values(b.credits || {}).reduce((a, n) => a + n, 0), most = Math.max(...spend.bars.map(rich), 1), share = heard.length ? (rows.length ? 68 : 0) : 100
    const names = [...new Set(spend.models.map(r => r.model))], ink = m => INK[Math.min(names.indexOf(m), INK.length - 1)]
    const sums = spend.bars.map(b => Object.values(b.models).reduce((a, n) => a + n, 0)), top = Math.max(...sums, 1), all = spend.models.reduce((a, r) => a + r.total, 0), used = sums.filter(Boolean).length
    const paid = tr`ElevenLabs ${Object.values(spend.credits).reduce((a, n) => a + n, 0).toLocaleString()} 크레딧`
    big.textContent = kind === 'voice' ? `${PAST[spendUnit]} ${paid}` : tr`${PAST[spendUnit]} ${all.toLocaleString()} 토큰` + (heard.length ? ' · ' + paid : '')
    legend.hidden = kind !== 'all'; sub.hidden = about.hidden = kind === 'voice'
    sub.textContent = all ? tr`안 쓴 때를 빼면 ${{minute: tr('1분'), hour: tr('1시간'), day: tr('하루')}[spendUnit]} 평균 ${Math.round(all / used).toLocaleString()} · 가장 많을 때 ${Math.max(...sums).toLocaleString()}` : tr('이 기간에는 쓴 토큰이 없어요.')
    bars.setAttribute('aria-label', tr`${PAST[spendUnit]} 토큰 사용량 그래프. 자세한 숫자는 아래 표에 있어요`)
    bars.replaceChildren(...spend.bars.map((b, i) => h('div', {title: [kind === 'voice' ? b.at : `${b.at} · ${sums[i].toLocaleString()}`, ...(kind === 'voice' ? [] : Object.entries(b.models)).map(([m, n]) => `${m} ${n.toLocaleString()}`), ...(kind === 'ai' ? [] : Object.entries(b.credits || {})).map(([m, n]) => tr`${voiceName(m)} ${n.toLocaleString()} 크레딧`)].join('\n')}, heard.filter(m => b.credits?.[m]).map(m => h('i', {style: `height:${b.credits[m] / most * (100 - share)}%;background:${soundInk(heard.indexOf(m))}`})), (rows.length ? names : []).filter(m => b.models[m]).map(m => h('i', {style: `height:${b.models[m] / top * share}%;background:${ink(m)}`})))))
    ends.replaceChildren(h('span', {}, spend.bars[0].at), h('span', {}, spend.bars.at(-1).at))
    body.replaceChildren(...(rows.length || heard.length ? [...rows.map(r => h('tr', {}, h('td', {}, h('span', {class: 'key', style: `background:${ink(r.model)}`}), r.model, h('br'), h('small', {class: 'hint'}, WHO[r.who] || BRAIN[r.who]?.[0] || r.who)), ...[r.input + r.written, r.cached, r.output, r.total, r.calls].map(n => h('td', {class: 'bt-number'}, n.toLocaleString())))), ...heard.map((m, i) => h('tr', {}, h('td', {}, h('span', {class: 'key', style: `background:${soundInk(i)}`}), voiceName(m), h('br'), h('small', {class: 'hint'}, 'ElevenLabs')), ...['-', '-', '-', tr`${spend.credits[m].toLocaleString()} 크레딧`, '-'].map(x => h('td', {class: 'bt-number'}, x))))] : [h('tr', {}, h('td', {colSpan: 6}, tr('아직 없어요')))]))
  })
  look()
  const again = setInterval(() => units.isConnected ? look() : clearInterval(again), 10000)
  send({t: 'quota'})
  return [h('h2', {}, tr('남은 사용량')), quotaBox(), h('h2', {}, tr('쓴 양')), h('div', {class: 'foot', style: 'flex-wrap:wrap'}, units, kinds), h('section', {class: 'card pad'}, big, sub, bars, ends, legend), pad(tr('모델별'), h('div', {class: 'bt-table-wrap'}, h('table', {class: 'bt-table'}, h('thead', {}, h('tr', {}, h('th', {}, tr('모델')), ...[tr('새 입력'), tr('캐시 입력'), tr('출력'), tr('합계'), tr('횟수')].map(x => h('th', {class: 'bt-number'}, x)))), body)), about),
    h('p', {class: 'hint'}, tr('로봇이 부른 AI만 세요. 내 에이전트가 MCP로 로봇을 쓸 때의 토큰은 그 에이전트 쪽에 잡혀요. 이 Mac에서 도는 음성인식과 목소리는 토큰도 크레딧도 쓰지 않아요. ElevenLabs 숫자에는 다른 앱에서 쓴 것도 들어 있어요.'))]
}

// 에이전트

const ago = t => { if (!t) return tr('이번에 켠 뒤로는 아직 안 썼어요'); const s = Date.now() / 1000 - t; return s < 60 ? tr('방금 썼어요') : s < 3600 ? tr`${Math.floor(s / 60)}분 전에 썼어요` : tr`${Math.floor(s / 3600)}시간 전에 썼어요` }
async function copy(text) { try { await navigator.clipboard.writeText(text); toast(tr('복사했어요')) } catch { toast(tr('복사하지 못했어요. 글을 눌러 직접 복사해 주세요')) } }
function agentPage() {
  const brains = h('div', {class: 'tiles', role: 'group', 'aria-label': tr('말로 시킬 에이전트')}), more = h('section', {class: 'card'}), list = h('section', {class: 'card'}), skills = h('section', {class: 'card'}), made = h('div', {class: 'bt-stack'})
  const kind = h('select', {class: 'bt-field', 'aria-label': tr('내 에이전트'), style: 'flex:1'})
  brains.append(...Object.entries(BRAIN).map(([k, v]) => h('button', {type: 'button', class: 'bt-item tile words', 'data-v': k, onclick: () => set({brain: k})}, h('span', {}, v[0]), h('small', {}, v[1]), check())))
  const only = (test, node) => { hook('settings', () => node.hidden = !test(settings.brain)); return node }
  const free = h('p', {class: 'warn'}, tr('파일을 고치거나 명령을 실행할 때 폰에서 묻지 않을 수 있어요. 음성은 잘못 들릴 수 있으니 꼭 필요할 때만 쓰세요.'))
  hook('settings', () => free.hidden = settings.agent_access !== 'own')
  more.append(line(tr('에이전트 세션'), tr('선택한 에이전트에 마주 MCP가 자동으로 연결돼요. 새 세션은 이전 대화와 허락을 이어받지 않아요.'), button(tr('새 세션 시작'), () => send({t: 'agent_new'}), 'bt-primary')),
    toggle('agent_resume', tr('재시작 후 대화 이어가기'), tr('켜면 12시간 안에 같은 에이전트로 돌아왔을 때 이전 세션을 불러와요.')),
    only(b => b === 'acp', text('agent_command', tr('실행 명령'), tr('ACP로 켜는 명령이에요. 예: gemini --acp, goose acp'))),
    only(b => b !== 'acp', pick('agent_model', tr('모델'), () => ['', ...(agentModels?.brain === settings.brain ? agentModels.items : [])], v => v || tr('에이전트에 설정된 모델'))),
    text('agent_folder', tr('일할 폴더'), tr('비워 두면 홈에서 시작해요. 폴더를 지정해도 접근 범위는 에이전트 권한에 따라 달라요.')),
    only(b => b !== 'acp', h('div', {}, line(tr('파일 수정과 명령 실행'), null, segments('agent_access', ['ask', 'own'], {ask: tr('폰에서 물어보기'), own: tr('에이전트 설정대로')}, tr('파일 수정과 명령 실행'))), free)),
    only(b => b === 'acp', h('p', {class: 'hint', style: 'padding:10px 16px'}, tr('허락을 물을지는 그 에이전트의 설정을 따라요. 물으면 폰에 떠요.'))))
  let asked
  hook('settings', () => {
    const b = settings.brain || 'builtin'
    for (const t of brains.children) { t.setAttribute('aria-pressed', String(t.dataset.v === b)); const gone = agents && agents.here[t.dataset.v] === false; t.disabled = gone && t.dataset.v !== b; t.querySelector('small').textContent = gone ? tr('이 Mac에 없어요') : BRAIN[t.dataset.v][1] }
    more.hidden = b === 'builtin'
    if (!more.hidden && asked !== b) { asked = b; send({t: 'agent_models'}) }
  })
  send({t: 'agents'})
  const again = setInterval(() => box.isConnected ? send({t: 'agents'}) : clearInterval(again), 10000)
  hook('agents', () => {
    if (!agents) return
    if (!kind.options.length) kind.append(...Object.entries(agents.kinds).map(([k, v]) => h('option', {value: k}, v)))
    made.replaceChildren(...(agentMade ? [h('b', {}, agentMade.where), h('pre', {class: 'snippet', tabindex: 0}, agentMade.text), h('p', {class: 'hint'}, tr('비밀 토큰이 들어 있어서 지금만 보여요. 넣은 다음 에이전트를 새로 켜 주세요.')), h('div', {class: 'foot'}, button(tr('다 넣었어요'), () => { agentMade = undefined; tell('agents') }, 'bt-quiet'), h('span', {class: 'push'}), button(tr('복사'), () => copy(agentMade.text), 'bt-primary'))] : []))
    list.replaceChildren(...(agents.clients.length ? agents.clients.map(c => line(c.title, ago(c.seen), button(tr('연결 끊기'), () => ask(tr`${c.title} 연결을 끊을까요?`, tr('이 에이전트는 바로 로봇을 못 쓰게 돼요. 다시 쓰려면 연결을 새로 만들어야 해요.'), tr('연결 끊기'), () => { if (agentMade?.id === c.id) agentMade = undefined; send({t: 'agent_drop', id: c.id}) })))) : [line(tr('아직 연결한 에이전트가 없어요'))]))
    skills.replaceChildren(...agents.skills.map(s => line(s.title, `${s.who} · ${s.path}`, s.state !== 'none' && h('span', {class: 'dot ' + (s.state === 'same' ? 'on' : '')}, s.state === 'same' ? tr('설치됨') : tr('옛 버전')), s.state !== 'same' && button(s.state === 'old' ? tr('새로 고치기') : tr('설치'), () => send({t: 'skill', name: s.name, on: true}), 'bt-primary'), s.state !== 'none' && button(tr('지우기'), () => send({t: 'skill', name: s.name, on: false})))))
    tell('settings')
  })
  const view = h('div'); hook('screen', () => view.replaceChildren(screenNow ? drawScreen(screenNow) : h('p', {class: 'sub'}, tr('지금 띄운 화면이 없어요.'))))
  const box = pad(tr('내 에이전트에서 마주 쓰기'), h('p', {class: 'sub'}, tr('쓰던 에이전트가 폰에 화면을 띄우고, 말하고, 물어볼 수 있게 돼요. MCP를 지원하면 무엇이든 돼요.')), h('div', {class: 'form'}, kind, button(tr('연결 만들기'), () => send({t: 'agent_add', kind: kind.value}), 'bt-primary')), made)
  return [pad(tr('말로 시킬 에이전트'), h('p', {class: 'sub'}, tr('로봇을 부르면 누가 대답할지 골라요. 고른 에이전트는 늘 켜 두고, 그 에이전트의 스킬과 도구를 그대로 써요.')), brains), more, box, h('h2', {}, tr('연결된 에이전트')), list, h('h2', {}, tr('스킬')), h('p', {class: 'sub'}, tr('언제 화면에 띄우고 언제 말할지 에이전트에게 알려주는 설명서예요. 없어도 되지만 있으면 더 알아서 써요.')), skills,
    boardPad(), pad(tr('지금 폰 화면'), view, h('div', {class: 'foot'}, h('span', {class: 'push'}), button(tr('시험 화면 띄우기'), () => send({t: 'screen_test'}))))]
}
function drawScreen(s) {
  const one = b => {
    if (b.type === 'text') return h('div', {style: 'white-space:pre-wrap'}, b.text)
    if (b.type === 'number') return h('div', {}, h('div', {class: 'big'}, b.value), h('small', {}, b.label))
    if (b.type === 'list') return h('ul', {}, b.items.map(x => h('li', {}, x)))
    if (b.type === 'table') return h('table', {}, b.rows.map(r => h('tr', {}, r.map(c => h('td', {}, c)))))
    if (b.type === 'progress') return h('div', {}, h('div', {class: 'bt-row bt-between'}, h('span', {}, b.label), h('b', {}, Math.floor(b.value) + '%')), h('div', {class: 'bar'}, h('i', {style: `width:${b.value}%`})))
    if (b.type === 'chart') { const top = Math.max(...b.values.map(Math.abs)) || 1; return h('div', {role: 'img', 'aria-label': `${b.label} ${b.values.join(', ')}`}, h('small', {}, b.label), h('div', {class: 'bars'}, b.values.map(v => h('i', {style: `height:${Math.abs(v) / top * 100}%`})))) }
    if (b.type === 'image') return h('img', {src: 'data:image/jpeg;base64,' + b.data, alt: ''})
    return h('div', {class: 'keys'}, b.items.map(x => h('span', {}, x)))
  }
  return h('div', {class: 'screen'}, h('div', {}, h('small', {}, s.by), h('h3', {}, s.title)), s.blocks.map(one))
}

// 계정

async function api(what, body) {
  const r = await fetch('/api/' + what, body ? {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)} : {})
  const m = await r.json().catch(() => ({error: tr('서버가 답하지 않았어요')}))
  if (!r.ok) throw Error(m.error || tr('다시 로그인해 주세요'))
  return m
}
function form(fields, yes, run, cls = 'bt-primary') {
  const bad = h('p', {class: 'badmsg', role: 'alert'}), inputs = fields.map(([name, label, type, auto]) => h('input', {class: 'bt-field', name, type, autocomplete: auto, required: true, 'aria-label': label}))
  const go = h('button', {class: 'bt-button ' + cls}, yes)
  return h('form', {class: 'bt-stack', onsubmit: async e => { e.preventDefault(); go.disabled = true; bad.textContent = ''; try { await run(Object.fromEntries(inputs.map(i => [i.name, i.value]))) } catch (x) { bad.textContent = x.message } go.disabled = false }}, fields.map((f, i) => h('label', {class: 'label'}, f[1], inputs[i])), bad, go)
}
const twice = v => { if (v.password !== v.again) throw Error(tr('비밀번호 두 개가 서로 달라요')) }
const makeAccount = then => form([['user', tr('아이디'), 'text', 'username'], ['password', tr('비밀번호 (8자 이상)'), 'password', 'new-password'], ['again', tr('비밀번호 한 번 더'), 'password', 'new-password']], tr('계정 만들기'), async v => { twice(v); await api('create', {user: v.user, password: v.password}); me = {...await api('state')}; connect(); then?.() })
function gate() {
  clear()
  agentMade = llmPick = undefined
  document.querySelectorAll('dialog').forEach(d => d.remove())
  document.getElementById('toast').textContent = ''
  app.replaceChildren(h('main', {class: 'gate'}, h('div', {class: 'hero', style: 'height:150px'}, face({style: 'round', mood: 'neutral'})), h('div', {}, h('h1', {}, tr('다시 만나서 반가워요')), h('p', {class: 'sub'}, tr('로그인하면 로봇 설정을 바꿀 수 있어요.'))),
    form([['user', tr('아이디'), 'text', 'username'], ['password', tr('비밀번호'), 'password', 'current-password']], tr('로그인'), async v => { await api('login', v); await boot() }), me.oidc?.enabled && h('a', {class: 'bt-button', href: '/auth/oidc/start', style: 'text-align:center;text-decoration:none'}, tr('OIDC로 로그인'))))
}
function accountPage() {
  if (!me.account) return [pad(tr('계정 만들기'), h('p', {class: 'sub'}, tr('지금은 이 Mac을 쓰는 사람이면 누구나 콘솔을 열 수 있어요. 계정을 만들면 로그인해야 열려요.')), makeAccount(show))]
  const o = me.oidc || {}, on = h('input', {type: 'checkbox', class: 'bt-switch', role: 'switch', checked: o.enabled, 'aria-label': tr('OIDC 로그인 쓰기')}), issuer = h('input', {class: 'bt-field', type: 'url', value: o.issuer || '', placeholder: 'https://keycloak.example.com/realms/home', 'aria-label': tr('발급자 주소')}), id = h('input', {class: 'bt-field', value: o.client_id || 'maju', 'aria-label': tr('클라이언트 ID')}), secret = h('input', {class: 'bt-field', type: 'password', 'data-1p-ignore': true, 'data-bwignore': true, 'data-lpignore': 'true', placeholder: o.secret ? tr('저장돼 있어요') : tr('없으면 비워 두세요'), autocomplete: 'off', 'aria-label': tr('클라이언트 비밀값')})
  const save = async () => { try { me = {...me, ...await api('oidc', {enabled: on.checked, issuer: issuer.value, client_id: id.value, secret: secret.value})}; toast(tr('저장했어요')); show() } catch (x) { toast(x.message) } }
  return [card(line(me.user, tr('이 Mac의 콘솔 계정'), button(tr('로그아웃'), async () => { await api('logout', {}); location.reload() }))),
    pad(tr('OIDC 로그인'), h('p', {class: 'sub'}, tr('Keycloak 같은 계정으로도 들어올 수 있게 해요. 연결해 둔 사람만 들어올 수 있고, 비밀번호 로그인은 그대로 남아요.')), h('label', {class: 'bt-row bt-between'}, h('b', {}, tr('OIDC 로그인 쓰기')), on), h('label', {class: 'label'}, tr('발급자 주소'), issuer), h('label', {class: 'label'}, tr('클라이언트 ID'), id), h('label', {class: 'label'}, tr('클라이언트 비밀값'), secret), h('p', {class: 'hint'}, tr('OIDC 서버에 등록할 돌아올 주소 '), h('code', {}, me.callback)), h('div', {class: 'foot'}, h('span', {class: 'push'}), button(tr('저장'), save, 'bt-primary'))),
    o.enabled && card(line(tr('연결된 사람'), o.people?.length ? o.people.join(', ') : tr('아직 없어요. 연결해야 OIDC로 로그인할 수 있어요'), o.people?.length > 0 && button(tr('모두 끊기'), async () => { me = {...me, ...await api('unlink', {})}; show() }), h('a', {class: 'bt-button', href: '/auth/oidc/start?link=1', style: 'text-decoration:none'}, tr('내 계정 연결')))),
    pad(tr('비밀번호 바꾸기'), form([['old', tr('지금 비밀번호'), 'password', 'current-password'], ['password', tr('새 비밀번호 (8자 이상)'), 'password', 'new-password'], ['again', tr('새 비밀번호 한 번 더'), 'password', 'new-password']], tr('바꾸기'), async v => { twice(v); await api('password', {old: v.old, password: v.password}); toast(tr('비밀번호를 바꿨어요. 다른 브라우저는 로그아웃됐어요')); connect(); show() }, ''))]
}

// 화면

const go = p => { page = p; history.replaceState(null, '', '#' + p); show(); scrollTo(0, 0) }
function wirelessLine() {
  const i = h('input', {type: 'checkbox', class: 'bt-switch', role: 'switch', 'aria-label': tr('무선으로 쓰기'), onchange: () => { if (i.checked) toast(tr('USB를 한 번 꽂은 채로 켜면 폰이 이 Mac을 기억해요')); send({t: 'air', on: i.checked}) }}), now = h('span', {class: 'dot'})
  hook('settings', () => i.checked = !!settings.air)
  const say = () => { now.hidden = !settings.air; now.textContent = setup?.phone ? (setup.wireless ? tr('무선으로 연결됨') : tr('USB로 연결됨')) : tr('폰 끊김'); now.className = 'dot ' + (setup?.phone ? 'on' : 'off') }
  hook('setup', say); hook('settings', say)
  return line(tr('무선으로 쓰기'), tr('같은 Wi-Fi에서 선 없이 써요. 폰은 충전기에 꽂아 두세요. Wi-Fi가 끊기면 팔이 누워요'), now, i)
}
function linkRow(to, title, value) { const s = h('span'); hook('settings', () => s.textContent = value()); hook('status', () => s.textContent = value()); return h('button', {type: 'button', class: 'link', onclick: () => go(to)}, h('b', {}, title), s) }
const VIEW = {
  home: () => [hero(), h('div', {class: 'top'}, title1(), stateDots(), ...standButtons()), missing(), noteLine(),
    card(linkRow('face', tr('얼굴'), () => FACE[settings.face] || packs.find(x => x.id === settings.face)?.name || myFace().name || ''), linkRow('voice', tr('목소리'), () => VOICE[settings.voice]?.[0] || ''), linkRow('mind', tr('부르는 이름'), () => (settings.names || []).join(', ')), linkRow('agents', tr('대답하는 AI'), thinker), linkRow('usage', tr('남은 사용량'), () => quotas.map(q => typeof q.left_percent === 'number' ? `${q.title} ${q.left_percent}%` : q.need ? tr`${q.title} 키 필요` : '').filter(Boolean).join(' · ') || '-'), linkRow('body', tr('얼굴 따라오기'), () => settings.follow ? tr('켜짐') : tr('꺼짐')), linkRow('device', tr('모터'), () => { const q = status?.body.health; return q ? tr`최고 ${Math.max(...Object.values(q.temperature))}°C · ${q.voltage.toFixed(1)} V` : '-' })),
    pad(tr('최근 대화'), logBox(4), talkForm())],
  talk: () => [pad(null, logBox(0, true), talkForm()), card(line(tr('대화 기억'), tr('지우면 지금까지 나눈 말을 잊어요. 성격과 설정, 오래 남는 기억은 그대로예요'), button(tr('기억 지우기'), () => send({t: 'forget'}))))],
  face: () => [hero(), subtitleControls(), pad(tr('얼굴 종류'), faceTiles()), packPad(), makerPad(), card(line(tr('화면 방향'), tr('자동은 긴 내용을 보여줄 때만 세로로 돌아요'), segments('screen', ['auto', 'landscape', 'portrait'], SCREEN, tr('화면 방향'))), range('screen_seconds', tr('화면 저절로 닫기'), 0, 180, tr('초'), tr('에이전트가 띄운 화면과 끝난 작업 카드가 이만큼 뒤에 닫혀요. 0이면 직접 닫을 때까지 남아요. 질문은 답할 때까지 기다려요'), 5), line(tr('세로 화면 시험'), null, button(tr('보여주기'), () => send({t: 'page'})))), pad(tr('표정'), chips(choices.moods, MOOD, 'mood')), pad(tr('눈 동작'), chips(choices.eyes, EYE, 'eyes')), pad(tr('몸짓'), h('p', {class: 'hint'}, tr('팔이 서 있을 때만 움직여요.')), chips(choices.moves, MOVE, 'move'))],
  voice: () => [pad(tr('말하는 방식'), voiceTiles()), card(...voiceDetail()), quotaBox('voice'), h('h2', {}, tr('귀')), card(toggle('auto_listen', tr('이름을 부르면 대답하기'), tr('마이크가 계속 켜져 있어요. 로봇에게 한 말이 아니면 이 Mac에서 바로 버려요')), toggle('gaze', tr('보고 말하면 대답하기'), tr('로봇을 쳐다보고 말하면 이름을 안 불러도 대답해요. 이름을 부르면 대답하기도 켜져 있어야 해요')), toggle('barge', tr('말하는 중에 끼어들기'), tr('로봇이 말하는 동안 말을 걸면 멈추고 들어요. 이름은 안 불러도 돼요')), pick('stt', tr('음성인식'), () => choices.stt || [], v => STT[v] || v, tr('대화를 받아쓰는 모델이에요')))],
  mind: () => [card(namesLine()), pad(tr('성격'), ...personaBox()), card(linkRow('agents', tr('대답하는 AI'), thinker), range('talk_minutes', tr('먼저 말 걸기'), ...choices.ranges.talk_minutes, tr('분'), tr('이만큼 조용했다가 다시 만나면 먼저 말해요. 0이면 안 해요'), 5), text('city', tr('사는 곳'), tr('입력하면 Open-Meteo에 주기적으로 날씨를 묻고 AI에 도시를 알려요. 자동 조회를 끄려면 비워 두세요.'))), quietHours()],
  body: () => [pad(tr('고개 돌려보기'), h('div', {class: 'arrows'}, h('i'), arrow('up', '↑', tr('위')), h('i'), arrow('left', '←', tr('로봇의 왼쪽')), arrow('center', '•', tr('정면')), arrow('right', '→', tr('로봇의 오른쪽')), h('i'), arrow('down', '↓', tr('아래')), h('i')), h('p', {class: 'hint', style: 'text-align:center'}, tr('방향은 로봇이 볼 때 기준이에요. 15초 뒤 다시 얼굴을 따라가요.'))),
    card(toggle('follow', tr('얼굴 따라오기')),
      range('stand_speed', tr('일어나는 빠르기'), ...choices.ranges.stand_speed, tr('°/초'), tr`최대 ${choices.ranges.stand_speed[1]}°/초. 조금씩 올리고 흔들리면 낮추세요.`),
      range('lie_speed', tr('눕는 빠르기'), ...choices.ranges.lie_speed, tr('°/초'), tr`최대 ${choices.ranges.lie_speed[1]}°/초. 보호 동작으로 누울 때는 최대 30°/초예요.`),
      range('speed', tr('따라오는 빠르기'), ...choices.ranges.speed, tr('°/초'), tr('상하는 최대 60°/초예요. 좌우는 조금씩 올리고 흔들리면 낮추세요.')),
      range('yaw_range', tr('고개 좌우'), 10, 80, '°', tr('선 여유를 보고 늘려 주세요')), range('pan_range', tr('몸통 좌우'), 0, 90, '°', tr('고개로 모자랄 때 1번 모터가 돌아요')), range('pitch_range', tr('고개 들기'), 5, 75, '°'),
      range('rise', tr('팔을 드는 높이'), ...choices.ranges.rise, '%', tr`얼굴을 따라갈 때의 높이 한도예요. 100%를 넘기기 전에 케이블과 주변 여유를 확인하세요. 최대 ${choices.ranges.rise[1]}%`)), h('h2', {}, tr('감각')),
    card(toggle('sharp', tr('얼굴을 더 꼼꼼히 찾기'), tr('멀거나 어두워도 잘 찾지만 조금 느려요')), toggle('touch', tr('쓰다듬기')), toggle('nudge', tr('졸면 깨우기'), tr('앞에서 15초쯤 눈을 감고 있으면 말로 깨워요')), toggle('proximity', tr('손이 가까이 오면 움찔')), toggle('motion', tr('톡 치거나 기울이면 반응')), toggle('light', tr('어두우면 잠자기')), range('dark_lux', tr('어둡다고 느끼는 밝기'), 0, 50, ' lx'), range('startle', tr('큰 소리에 놀라기'), 0, 100, '', tr('0이면 꺼져요'))), pad(tr('지금 느끼는 것'), senseGrid())],
  space: () => space.spacePage({h, button, line, card, pad, ask, hook, send, toast, go, read: () => ({status, setup, phones, settings})}),
  agents: () => agentPage(),
  llm: () => llmBox(),
  memory: () => memoryPage(),
  plugins: () => pluginPage(),
  usage: () => usagePage(),
  models: () => modelPage(),
  perms: () => rightsPage(),
  tasks: () => [pad(tr('작업할 폴더'), h('p', {class: 'sub'}, tr('기본 대화에서 OpenCode에 일을 맡길 때만 써요. 비우면 에이전트의 시작 폴더나 홈에서 새 세션을 열어요. 한 줄에 하나씩 적으면 첫 폴더가 기본이고, 시작 전에는 폰에서 확인해요.')), projects()), pad(tr('맡긴 일'), taskList())],
  device: () => [h('h2', {}, tr('폰')), h('section', {class: 'card pad'}, phoneBox()), card(wirelessLine()), h('h2', {}, tr('팔')), h('section', {class: 'card pad'}, armBox()), noteLine(), pad(tr('모터'), motorTable()), card(line(tr('움직이는 방향 확인'), tr('다음에 설 때 조금 움직여 보고 방향을 다시 맞춰요'), button(tr('다시 확인'), () => { send({t: 'recheck'}); toast(tr('다음에 설 때 확인할게요')) })), line(tr('언어'), tr('화면과 로봇이 쓰는 말이에요. 폰 앱은 폰의 언어를 따라가요'), h('select', {class: 'bt-field', 'aria-label': 'Language', onchange: e => set({language: e.target.value})}, h('option', {value: 'auto', selected: settings.language === 'auto'}, tr('Mac과 같게')), Object.entries(languages).map(([k, v]) => h('option', {value: k, selected: settings.language === k}, v)))), line(tr('처음 설정 안내'), tr('계정부터 목소리까지 차례로 다시 볼 수 있어요'), button(tr('열기'), () => { step = 0; show() })))],
  account: accountPage}
const arrow = (way, sign, label) => h('button', {type: 'button', class: 'bt-button', 'aria-label': label, title: label, onclick: () => send({t: 'look', way, degrees: 20})}, sign)
function title1() { const t = h('h1'); hook('settings', () => t.textContent = settings.names?.[0] || tr('마주')); return t }
function senseGrid() { const g = h('div', {class: 'bt-row'}); hook('status', () => { if (!status?.phone) return g.replaceChildren(tr('폰 끊김')); const s = status.senses, f = s.face, b = status.body; g.replaceChildren(...[b.face && Number.isFinite(f?.dist) ? tr`얼굴 ${f.dist.toFixed(1)} m` : tr('얼굴 안 보임'), b.face && f?.facing && tr('나를 보는 중'), b.face && f?.count > 1 && tr`사람 ${f.count}명`, s.fps !== undefined && tr`초당 ${Math.round(s.fps)}번 찾음`, s.lux !== undefined && tr`밝기 ${Math.round(s.lux)} lx`, s.near && tr('가까이 무언가 있음'), s.battery !== undefined && tr`폰 배터리 ${s.battery}%`, s.phone_temp && tr`폰 ${Math.round(s.phone_temp)}°C`, tr`고개 좌우 ${Math.round(b.yaw)}° 위아래 ${Math.round(b.pitch)}°`].filter(Boolean).map(x => h('span', {class: 'bt-chip', style: 'cursor:default'}, x))) }); return g }
function motorTable() { const body = h('tbody'); hook('status', () => { const b = status?.body; if (b) body.replaceChildren(...Object.entries(JOINT).map(([k, n]) => h('tr', {}, h('td', {}, n), h('td', {class: 'bt-number'}, b.joints[k] === undefined ? '-' : b.joints[k].toFixed(1) + '°'), h('td', {class: 'bt-number'}, b.health ? b.health.temperature[k] + '°C' : '-'), h('td', {class: 'bt-number'}, b.health ? b.health.load[k] + '%' : '-')))) }); return h('div', {class: 'bt-table-wrap'}, h('table', {class: 'bt-table'}, h('thead', {}, h('tr', {}, h('th', {}, tr('모터')), ...[tr('각도'), tr('온도'), tr('힘')].map(x => h('th', {class: 'bt-number'}, x)))), body)) }
function projects() { const a = h('textarea', {class: 'bt-field', 'aria-label': tr('프로젝트 폴더'), placeholder: tr('/Users/이름/projects/blog')}); hook('settings', () => { if (document.activeElement !== a) a.value = (settings.projects || []).join('\n') }); return h('div', {class: 'bt-stack'}, a, h('div', {class: 'foot'}, h('span', {class: 'push'}), button(tr('폴더 저장'), () => set({projects: a.value.split('\n').map(x => x.trim()).filter(Boolean)}), 'bt-primary'))) }
function taskList() { const box = h('div'); hook('tasks', () => box.replaceChildren(...(tasks.length ? tasks.slice().reverse().map(t => line(`${t.project} · ${TASK[t.state] || t.state}`, [t.instruction, t.now, t.result?.slice(0, 400)].filter(Boolean).join(' — '), ['running', 'permission', 'question'].includes(t.state) && button(tr('중단'), () => send({t: 'stop_task', id: t.id})))) : [h('p', {class: 'sub'}, tr('아직 맡긴 일이 없어요. “블로그 테스트 돌려줘”처럼 말해 보세요.'))]))); return box }

// 처음 설정 안내

const STEPS = [
  {name: tr('계정'), title: tr('안녕하세요! 먼저 계정을 만들까요?'), sub: tr('계정을 만들면 이 Mac에서 콘솔을 열 때 로그인이 필요해요. 연결된 폰과 에이전트는 각자의 토큰을 써요.'), body: () => me.account ? [h('div', {class: 'card'}, line(me.user || tr('계정'), tr('이미 있는 계정을 그대로 써요'), h('span', {class: 'dot on'}, tr('준비됨'))))] : [h('section', {class: 'card pad'}, makeAccount(() => { step = 1; show() }))], skip: () => me.account ? tr('다음') : tr('계정 없이 계속')},
  {name: tr('폰'), title: tr('얼굴이 될 폰을 골라 주세요'), sub: tr('폰과 콘솔에 뜬 숫자가 같은지 확인하면 그 폰만 연결해요.'), body: () => [h('section', {class: 'card pad'}, phoneBox())], skip: () => setup?.serial ? tr('다음') : tr('나중에 하기')},
  {name: tr('팔'), title: tr('팔을 확인할게요'), sub: tr('저장된 캘리브레이션이 있으면 그대로 쓰면 돼요.'), body: () => [h('section', {class: 'card pad'}, armBox())], skip: () => ['absent', undefined].includes(setup?.arm.state) ? tr('나중에 하기') : tr('이대로 쓰기'), wait: () => ['center', 'range'].includes(setup?.cal.step)},
  {id: 'ai', name: 'AI', title: tr('어떤 AI가 대답할까요?'), sub: tr('말을 걸었을 때 생각하고 대답할 AI예요. 나중에 언제든 바꿀 수 있어요.'), body: () => thinkerBox(), skip: () => thinks() ? tr('다음') : tr('나중에 하기'), wait: () => llmBusy === 'save'},
  {id: 'ear', name: tr('귀'), title: tr('말을 알아듣게 할까요?'), sub: tr('말을 알아듣고 대답하려면 음성 모델이 필요해요. 이 Mac에 한 번만 받으면 돼요.'), body: () => earBox(), skip: () => hears() ? tr('다음') : tr('나중에 하기')},
  {name: tr('성격'), title: tr('뭐라고 부를까요?'), sub: tr('이름을 부르면 대답해요. 성격은 고르거나 직접 써도 돼요.'), body: () => [card(namesLine()), pad(tr('성격'), ...personaBox())], skip: () => tr('다음')},
  {name: tr('얼굴'), title: tr('얼굴과 목소리를 골라 주세요'), sub: tr('누르면 폰에 바로 나타나요. 언제든 바꿀 수 있어요.'), body: () => [pad(tr('얼굴'), faceTiles()), pad(tr('목소리'), voiceTiles()), card(...voiceDetail())], skip: () => tr('다음')},
  {name: tr('시작'), title: tr('준비됐어요!'), sub: tr('주변 30 cm를 비우고, 폰 선이 넉넉한지 본 다음 세워 보세요. 급할 때는 폰 화면을 2초 누르면 누워요.'), body: () => [card(h('div', {class: 'line'}, h('div', {class: 'what'}, stateDots()), h('div', {class: 'set'}, ...standButtons()))), noteLine()], skip: () => tr('시작하기')}]
function start() {
  const s = STEPS[step], next = button('', () => { if (step < STEPS.length - 1) { step++; show(); scrollTo(0, 0) } else { step = -1; send({t: 'onboard', done: true}); go('home') } }, step === 0 && !me.account ? 'bt-quiet' : 'bt-primary')
  const label = () => { next.textContent = s.skip(); next.disabled = !!s.wait?.() }
  for (const k of ['setup', 'settings', 'llm', 'shelf']) hook(k, label)
  app.replaceChildren(h('main', {class: 'start'}, h('div', {class: 'foot'}, h('b', {}, s.name), h('span', {class: 'push sub'}, `${step + 1} / ${STEPS.length}`)), h('div', {class: 'steps', 'aria-hidden': 'true'}, STEPS.map((_, i) => h('i', {class: i <= step ? 'on' : ''}))), h('div', {}, h('h1', {}, s.title), h('p', {class: 'sub'}, s.sub)), hero(), ...s.body(), h('div', {class: 'foot'}, step > 0 && button(tr('이전'), () => { step--; show() }, 'bt-quiet'), h('span', {class: 'push'}), step < STEPS.length - 1 && button(tr('건너뛰고 지금 설정 쓰기'), () => { step = -1; send({t: 'onboard', done: true}); go('home') }, 'bt-quiet'), next)))
}
function clear() { hooks = []; for (const f of faces) f.stop(); faces = [] }

function jumpToSetting(hit) {
  clearTimeout(toastTimer)
  document.getElementById('toast').textContent = ''
  go(hit.page)
  const main = app.querySelector('.page')
  const labels = [...main.querySelectorAll('h2, .what > b, .label, [aria-label], button, .tile > span')]
  const find = title => labels.find(el => el.getClientRects().length && (el.getAttribute('aria-label') === title || el.textContent.trim() === title))
  let label = hit.setting ? find(hit.label) : null
  if (!label && hit.parent) {
    label = find(hit.parent)
    toast(tr`먼저 “${hit.parent}” 설정을 확인해 주세요`)
  }
  const target = label?.closest('.line, .label, .tile') || label || main.querySelector('.top')
  if (target.tabIndex < 0) target.tabIndex = -1
  target.focus({preventScroll: true})
  const bounds = target.getBoundingClientRect()
  if (bounds.bottom > innerHeight - 32 || bounds.top < 0) target.scrollIntoView({block: 'center', behavior: 'instant'})
  target.classList.add('search-hit')
  setTimeout(() => target.classList.remove('search-hit'), 2400)
}

function settingsSearch(pages, menu) {
  const title = tr('설정 검색')
  const input = h('input', {type: 'search', class: 'bt-field', placeholder: title, 'aria-label': title, autocomplete: 'off', spellcheck: false,
    role: 'combobox', 'aria-autocomplete': 'list', 'aria-controls': 'setting-results', 'aria-expanded': 'false', 'aria-keyshortcuts': 'Meta+K Control+K'})
  const field = h('div', {class: 'bt-search finder'}, svg('M17 10.5a6.5 6.5 0 1 1-13 0 6.5 6.5 0 0 1 13 0ZM15 15l5 5'), input, h('kbd', {'aria-hidden': true}, '⌘K'))
  const list = h('div', {class: 'matches', id: 'setting-results', role: 'listbox', 'aria-label': title, hidden: true})
  const empty = h('p', {class: 'no-results', role: 'status', hidden: true}, tr('검색 결과가 없어요. 다른 단어로 찾아보세요.'))
  let hits = [], active = 0
  function select(i) {
    list.children[active]?.setAttribute('aria-selected', 'false')
    active = i
    const option = list.children[i]
    if (!option) return input.removeAttribute('aria-activedescendant')
    option.setAttribute('aria-selected', 'true')
    input.setAttribute('aria-activedescendant', option.id)
    option.scrollIntoView({block: 'nearest'})
  }
  function update() {
    hits = searchSettings(input.value, pages, tr)
    menu.hidden = !!input.value.trim()
    list.hidden = !hits.length
    empty.hidden = !menu.hidden || !!hits.length
    input.setAttribute('aria-expanded', String(!list.hidden))
    list.replaceChildren(hits.map((hit, i) => h('button', {type: 'button', role: 'option', tabIndex: -1, id: `result-${i}`, 'aria-selected': 'false',
      onclick: () => jumpToSetting(hit)}, svg(ICON[hit.page] || ICON.plugins), h('span', {}, hit.label, hit.setting && h('small', {}, hit.section)))))
    select(0)
  }
  input.oninput = update
  input.onkeydown = e => {
    if (e.isComposing) return
    if (e.key === 'Escape') { e.preventDefault(); input.value = ''; update(); return }
    if (!hits.length) return
    if (e.key === 'Enter') { e.preventDefault(); jumpToSetting(hits[active]) }
    if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
      e.preventDefault()
      select((active + (e.key === 'ArrowDown' ? 1 : -1) + hits.length) % hits.length)
    }
  }
  return [field, list, empty]
}

document.addEventListener('keydown', e => {
  if (!(e.metaKey || e.ctrlKey) || e.key.toLowerCase() !== 'k' || e.isComposing || document.querySelector('dialog[open]')) return
  const input = app.querySelector('.finder input')
  if (!input) return
  e.preventDefault()
  app.querySelector('.shell.wide .top button')?.click()
  input.focus()
  input.select()
})

function show() {
  clear()
  if (page !== 'agents') agentMade = undefined
  if (page !== 'llm' && step < 0) llmPick = undefined
  if (step >= 0) return start()
  const small = face({style: 'round', still: true}), name = h('span')
  hook('settings', () => name.textContent = settings.names?.[0] || tr('마주'))
  const pages = [...PAGES, ...(plugPages.length ? [null] : []), ...plugPages.map(p => ['plugin-' + p.id, p.title])]
  const menu = h('div', {class: 'sections'}, pages.map(p => p ? h('button', {type: 'button', 'aria-current': p[0] === page ? 'page' : undefined, onclick: () => go(p[0])}, svg(ICON[p[0]] || ICON.plugins), p[1]) : h('div', {class: 'gap'})))
  const nav = h('nav', {class: 'side', 'aria-label': tr('메뉴')}, h('div', {class: 'brand'}, small, name), settingsSearch(pages.filter(Boolean), menu), menu, h('footer', {}, stateDots(), quotaDots()))
  const title = PAGES.find(p => p?.[0] === page)?.[1] ?? plugPages.find(p => 'plugin-' + p.id === page)?.title ?? '', shell = h('div', {class: 'shell'}), fold = h('button', {type: 'button', class: 'bt-button bt-icon-button', onclick: () => { folded = !folded; localStorage.setItem('side', folded ? 'off' : 'on'); bend() }}, svg(ICON.side))
  const bend = () => { shell.classList.toggle('wide', folded); fold.setAttribute('aria-expanded', String(!folded)); fold.title = folded ? tr('메뉴 열기') : tr('메뉴 닫기'); fold.setAttribute('aria-label', fold.title) }
  bend()
  const warning = space && page !== 'space' && h('div', {class: 'warn bt-row bt-between', hidden: true}, h('b', {role: 'status'}), button(tr('공간과 안전'), () => go('space')))
  if (warning) hook('status', () => {
    const text = space.spaceWarning(status)
    warning.hidden = !text
    if (warning.firstChild.textContent !== text) warning.firstChild.textContent = text
  })
  const demo = h('p', {class: 'warn'}, tr('체험 모드 · 실제 기기와 연결하지 않아요. 종료하면 변경한 내용이 사라져요.'))
  hook('status', () => demo.hidden = !status?.demo)
  shell.append(nav, h('main', {class: 'page'}, h('div', {class: 'top'}, fold, page === 'home' ? h('b', {}, title) : h('h1', {}, title), ...(['face', 'body', 'space', 'device'].includes(page) ? standButtons() : [])), demo, warning, ...(VIEW[page] || plugView)()))
  app.replaceChildren(shell)
  nav.querySelector('[aria-current]')?.scrollIntoView({block: 'nearest', inline: 'center'})
}

// 서버

function mirror(m) {
  const f = faces.find(x => x.main)
  if (m.t === 'mood') f?.feel(m.name, m.name === 'thinking' ? 30000 : 9000)
  if (m.t === 'eyes') f?.play(m.name)
  if (m.t === 'say') { if (m.start) caption = ''; caption += m.text || ''; clearTimeout(captionTimer); if (m.end) captionTimer = setTimeout(() => { caption = ''; tell('caption') }, 3000 + caption.length * 110); tell('caption') }
}
function connect() {
  if (ws) { ws.onclose = null; ws.close() }
  ws = new WebSocket(`ws://${location.host}/console`)
  ws.onmessage = e => {
    const m = JSON.parse(e.data)
    if (m.t === 'hello') { if (built && built !== m.build) return location.reload(); built = m.build; packs = m.packs || []; settings = m.settings; choices = {...m.choices, ranges: m.ranges, moods: m.moods, moves: m.moves, eyes: m.eyes, eleven: m.eleven}; log = m.log; show() }
    else if (m.t === 'settings') { const spoke = settings.language; settings = m.settings; if (spoke !== settings.language) return location.reload(); tell('settings') }
    else if (m.t === 'status') { status = m; tell('status') }
    else if (m.t === 'setup') { const first = !setup; setup = m; if (first && !m.onboarded && step < 0) { step = 0; show() } else tell('setup') }
    else if (m.t === 'phones') { phones = m.items; tell('setup') }
    else if (m.t === 'installed') toast(m.text)
    else if (m.t === 'calibrated') { const far = Object.entries(m.moved).filter(([, d]) => Math.abs(d) > 8); toast(far.length ? tr`저장했어요. ${far.map(([n, d]) => `${JOINT[n]} ${Math.abs(d)}°`).join(', ')}만큼 예전과 달라요. 처음 세울 때 지켜봐 주세요` : tr('캘리브레이션을 저장했어요')) }
    else if (m.t === 'mirror') mirror(m.say)
    else if (m.t === 'log') { log = [...log, m.entry].slice(-80); tell('log') }
    else if (m.t === 'log_clear') {
      log = []
      clearTimeout(captionTimer)
      caption = ''
      tell('log')
      tell('caption')
      toast(tr('대화 기억을 지웠어요'))
    }
    else if (m.t === 'tasks') { tasks = m.items; tell('tasks') }
    else if (m.t === 'models') { models = m.items; if (llm && m.items.length) llmModels[llm.active] ??= m.items; tell('settings'); tell('llm'); tell('setup') }
    else if (m.t === 'llm') { llm = m; tell('llm') }
    else if (m.t === 'llm_models') { llmModels[m.name] = m.items; llmBusy = ''; llmBad = m.items.length ? '' : tr('연결은 됐지만 모델 목록이 비어 있어요. 이름을 직접 적어도 돼요'); tell('llm') }
    else if (m.t === 'llm_failed') { llmBusy = ''; llmBad = m.text; tell('llm'); tell('setup') }
    else if (m.t === 'llm_saved') { llmBusy = llmBad = ''; llmPick = undefined; toast(tr`이제 ${m.model}로 생각해요. 첫 글자까지 ${m.took}초` + (m.tools ? '' : tr(' · 이 모델은 표정이나 도구를 잘 못 쓸 수 있어요'))); show() }
    else if (m.t === 'agents') { agents = m; tell('agents') }
    else if (m.t === 'usage') { spend = m; tell('usage') }
    else if (m.t === 'nearby') { near = m.items; tell('nearby') }
    else if (m.t === 'board') { jobs = m.items; tell('board') }
    else if (m.t === 'face_code') { drawing = {id: '', ...m.face}; faceCode = ''; tell('maker') }
    else if (m.t === 'agent_made' && page === 'agents') { agentMade = m; tell('agents') }
    else if (m.t === 'agent_started') toast(tr('새 에이전트 세션을 시작했어요.'))
    else if (m.t === 'agent_models') { agentModels = m; tell('settings') }
    else if (m.t === 'screen') { screenNow = m.item; tell('screen') }
    else if (m.t === 'shelf') { shelf = m.items; tell('shelf'); tell('setup') }
    else if (m.t === 'rights') { rights = m; tell('rights') }
    else if (m.t === 'voices') { voices = m; tell('settings') }
    else if (m.t === 'plugins') { const before = JSON.stringify(plugPages); plugs = m.items; plugPages = m.pages; if (before !== JSON.stringify(plugPages) && step < 0) { if (page.startsWith('plugin-') && !plugPages.some(p => 'plugin-' + p.id === page)) page = 'plugins'; show() } else tell('plugins') }
    else if (m.t === 'plugin_reply') { waiting[m.ask]?.(m.data); delete waiting[m.ask] }
    else if (m.t === 'plugin_added') { const p = plugs?.find(p => p.id === m.id); toast(p?.on ? tr('새 버전으로 바꿨어요') : tr('넣었어요. 켜면 바로 써요')) }
    else if (m.t === 'memory') { notes = m.items; tell('memory') }
    else if (m.t === 'packs') { packs = m.items; tell('packs') }
    else if (m.t === 'pack') loadPack(m)
    else if (m.t === 'quota') { quotas = m.items; tell('quota') }
    else if (m.t === 'voice_found') { found = m.items; tell('found') }
    else if (m.t === 'eleven') { choices.eleven = m.saved; toast(m.saved ? tr('키를 저장했어요') : tr('키를 지웠어요')) }
    else if (m.t === 'error') { toast(m.text); if (llmBusy) { llmBusy = ''; llmBad = m.text; tell('llm'); tell('setup') } tell('settings') }
  }
  ws.onclose = () => { status = undefined; tell('status'); setTimeout(boot, 1500) }
}
async function boot() {
  try { me = await api('state') } catch { return setTimeout(boot, 1500) }
  if (me.account && !me.signed) { if (ws) { ws.onclose = null; ws.close(); ws = null } setup = undefined; return gate() }
  connect()
}
page = PAGES.some(p => p?.[0] === location.hash.slice(1)) ? location.hash.slice(1) : 'home'
const problem = new URLSearchParams(location.search).get('error')
if (problem) { toast(problem); history.replaceState(null, '', location.pathname + location.hash) }
boot()
