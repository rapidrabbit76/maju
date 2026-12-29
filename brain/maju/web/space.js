import {tr} from '/web/i18n.js'
import {armView} from '/web/arm.js'

const reasons = {
  review: tr('스캔을 마치고 정면에서 멈췄어요.'),
  clock: tr('폰의 시간 확인 응답이 늦거나 맞지 않아요.'), late: tr('촬영 후 감지 신호가 늦게 도착했어요.'),
  invalid: tr('감지 신호를 확인할 수 없어요.'), disconnect: tr('폰 끊김'),
  motor: tr('모터 연결을 확인한 뒤 다시 연결하세요.'), timeout: tr('스캔 시간이 초과됐어요.'),
  frames: tr('스캔 영상과 팔 위치를 맞출 수 없어요. 폰 연결과 가로 방향을 확인하세요.'),
  cancel: tr('스캔을 취소했어요.'),
  off: tr('감지 꺼짐'), waiting: tr('센서 신호 대기 중'), stale: tr('센서 신호가 끊겼어요'),
  near: tr('가까이 무언가 있음'), face: tr('얼굴이 너무 가까워요'), approach: tr('얼굴이 다가오고 있어요'),
  observer: tr('보조 폰을 확인하세요'), zone: tr('동작 범위를 벗어나요'), clear: tr('감지된 위험 없음'), limited: tr('동작 제한')
}
const observers = {
  off: tr('꺼짐'), waiting: tr('카메라 권한과 연결 대기 중'), learning: tr('배경을 익히는 중이에요. 구역을 비워 주세요.'),
  clear: tr('변화 없음'), blocked: tr('구역에 변화가 있어요'), invalid: tr('카메라 각도와 조명을 확인하세요'), lost: tr('보조 폰 연결이 끊겼어요')
}

const phases = {manual: tr('수동 스캔 중'), park: tr('팔을 내려놓고 완료를 누르세요.'), prepare: tr('센서와 이동 경로 확인 중'), center: tr('정면으로 이동 중'), sweep: tr('자동 스캔 중')}
const emptyScan = {
  no_frames: tr('스캔 데이터가 도착하지 않았어요. 폰 앱과 카메라 권한을 확인하세요.'),
  no_features: tr('특징점이 없어요. 조명을 밝히고 책등이나 물체 모서리를 비춰 보세요.'),
  no_depth: tr('같은 물체를 계속 비추며 폰을 옆으로 5~10 cm 천천히 옮기세요.')
}
const signalLoss = ['stale', 'waiting', 'disconnect', 'late', 'clock', 'invalid']
export function spaceWarning(status) {
  const s = status?.space
  if (s?.phase) return phases[s.phase]
  if (s?.held) {
    const {cause, phase} = s.stop
    const ready = s.resume === 'ready'
    if (cause === 'review' && ready) return tr('정면에서 대기 중이에요. 지도를 확인한 뒤 팔을 눕히거나 직접 추적을 재개하세요.')
    const title = cause === 'review' ? '' : phase ? tr('스캔 중단') : tr('추적 중단')
    const detail = s.ready && signalLoss.includes(cause) ? tr('감지 신호가 돌아왔어요.') : reasons[cause]
    let action
    if (s.resume === 'lower') action = tr('내려갈 길을 비우고 먼저 팔을 눕혀 주세요.')
    else if (!s.ready) action = s.reason !== cause && reasons[s.reason]
    else if (!ready) action = tr('신호 안정화 중이에요.')
    else action = tr('주변을 확인한 뒤 직접 추적을 재개하세요.')
    return [title, [detail, action].filter(Boolean).join(' ')].filter(Boolean).join(' · ')
  }
  if (s?.guard && !s.ready) return reasons[s.reason] || reasons.waiting
  return ''
}

function svg(tag, attrs, text) {
  const el = document.createElementNS('http://www.w3.org/2000/svg', tag)
  for (const [key, value] of Object.entries(attrs)) el.setAttribute(key, value)
  if (text) el.textContent = text
  return el
}

function corners({x, y, z, w, d, h}) {
  return [-1, 1].flatMap(k => [[-1,-1], [1,-1], [1,1], [-1,1]].map(([i,j]) => [x+i*w/2, y+j*d/2, z+k*h/2]))
}

const rad = d => d*Math.PI/180
const presets = [[52,18], [0,90], [0,0], [90,0]]

function plot(scene, {arm, frames, points, landmarks, boxes, coverage, review, preview, picked}, {yaw, pitch, zoom}, render) {
  const c = Math.cos(rad(yaw)), s = Math.sin(rad(yaw)), u = Math.cos(rad(pitch)), v = Math.sin(rad(pitch))
  const project = ([x,y,z]) => [c*x+s*y, v*(s*x-c*y)-u*z, u*(s*x-c*y)+v*z]
  const grid = []
  for (let x = -200; x <= 500; x += 100) grid.push([[x,-300,0], [x,300,0]])
  for (let y = -300; y <= 300; y += 100) grid.push([[-200,y,0], [500,y,0]])
  const zones = boxes.map(corners)
  const axes = [[[500,0,0], 'X'], [[0,300,0], 'Y'], [[0,0,400], 'Z']].filter(([p]) => Math.hypot(...project(p).slice(0,2)) > 30)
  const phone = arm.length ? corners({x:arm.at(-1)[0], y:arm.at(-1)[1], z:arm.at(-1)[2], w:190,d:190,h:130}) : []
  const bounds = [...grid.flat(), ...axes.map(a => a[0]), ...zones.flat(), ...arm, ...phone, ...points, ...landmarks, ...(preview?.arm || [])].map(project)
  const xs = bounds.map(p => p[0]), ys = bounds.map(p => p[1])
  const left = Math.min(...xs), top = Math.min(...ys), w = Math.max(...xs)-left, h = Math.max(...ys)-top
  const width = scene.clientWidth || 520, height = scene.clientHeight || 280
  scene.setAttribute('viewBox', `0 0 ${width} ${height}`)
  const scale = zoom*Math.min((width-50)/w, (height-54)/h)
  const at = p => {
    const [u,v] = project(p)
    return [width/2 + (u-left-w/2)*scale, height/2 + (v-top-h/2)*scale]
  }
  const path = row => 'M' + row.map(at).join('L')
  const layer = svg('g', {'stroke-linejoin': 'round', 'stroke-linecap': 'round', fill: 'none'})
  layer.append(svg('path', {d: grid.map(path).join(''), stroke: 'var(--bt-line)'}))
  if (review?.free.length) {
    layer.append(svg('path', {d:review.free.map(p => `M${at(p)}h.1`).join(''), stroke:'var(--bt-success)', 'stroke-width': Math.max(3, Math.min(scale*16,12)), opacity:.36}))
  }
  if (review) {
    for (const [i, box] of review.obstacles.entries()) {
      const p = corners(box), highlight = i === picked
      const edges = p.slice(0,4).map((a,j) => path([a,p[j+4]])).join('')
      layer.append(svg('path', {d:path(p.slice(0,4))+'Z'+path(p.slice(4))+'Z'+edges, stroke:'var(--bt-warning)', fill:'var(--bt-honey)',
        'fill-opacity':highlight ? .38 : .08, 'stroke-width':highlight ? 2.5 : 1, opacity:highlight ? 1 : .72}))
    }
  }
  if (preview) {
    const stroke = routeColors[preview.state]
    layer.append(svg('path', {d:path(preview.arm.slice(1)),stroke,'stroke-width':4,'stroke-dasharray':'6 5'}))
    const [cx,cy] = at(preview.arm.at(-1))
    layer.append(svg('circle',{cx,cy,r:8,stroke,'stroke-width':3}))
  }
  if (pitch > 4) {
    for (let i = 0; i < 9; i++) {
      const arc = Array.from({length: 5}, (_,j) => {
        const angle = rad(10*i-44+2*j)
        return [360*Math.cos(angle),360*Math.sin(angle),0]
      })
      layer.append(svg('path', {d: path(arc), stroke: coverage[i] ? 'var(--bt-success)' : 'var(--bt-muted)',
        'stroke-width': coverage[i] ? 4 : 1.5, 'stroke-dasharray': coverage[i] ? 'none' : '3 3'}))
    }
  }
  for (const [end, label] of axes) {
    const [x,y] = at(end)
    layer.append(svg('path', {d: path([[0,0,0], end]), stroke: 'var(--bt-muted)', 'stroke-dasharray': '4 3'}),
      svg('text', {x: x+5, y: y-5, fill: 'var(--bt-ink)', 'font-weight': 650}, label))
  }
  for (const box of zones) {
    const edges = box.slice(0,4).map((p,i) => path([p,box[i+4]])).join('')
    layer.append(svg('path', {d: path(box.slice(0,4))+'Z'+path(box.slice(4))+'Z'+edges, stroke: 'var(--bt-error)', fill: 'var(--bt-error)', 'fill-opacity': .12, 'stroke-width': 1.5}))
  }
  if (landmarks.length) {
    const depths = landmarks.map(p => project(p)[2]), far = Math.min(...depths), span = Math.max(1, Math.max(...depths)-far)
    const groups = [[],[],[],[]]
    landmarks.forEach((p,i) => groups[Math.round(3*(depths[i]-far)/span)].push(`M${at(p)}h.1`))
    groups.forEach((rows,i) => {
      if (rows.length) layer.append(svg('path', {d: rows.join(''), stroke: 'var(--space-scene)', 'stroke-width': 3+i, opacity: .5+i/6}))
    })
  }
  const [x0,y0] = at([0,0,0])
  const solid = render({frames,view:[c,-v*s,u*s, s,v*c,-u*c, 0,u,v],width,height,x:x0,y:y0,zoom:scale})
  if (!solid && arm.length) {
    layer.append(svg('path', {d: path(arm.slice(1)), stroke: 'var(--bt-ink)', 'stroke-width': 6}))
    for (const p of arm.slice(1,5)) {
      const [cx,cy] = at(p)
      layer.append(svg('circle', {cx, cy, r: 5, stroke: 'var(--bt-ink)', 'stroke-width': 2.5, fill: 'var(--bt-surface)'}))
    }
    const [x,y] = at(arm.at(-1))
    layer.append(svg('rect', {x: x-17, y: y-11, width: 34, height: 22, rx: 7, fill: '#171719', stroke: 'var(--bt-muted)'}),
      svg('path', {d: `M${x-5} ${y-2}v4m10 -4v4`, stroke: 'var(--bt-honey)', 'stroke-width': 3.5}))
  }
  for (const p of points) {
    const [cx,cy] = at(p)
    layer.append(svg('circle', {cx, cy, r: 5, fill: 'var(--bt-honey)', stroke: 'var(--bt-warning)', 'fill-opacity': .75}))
  }
  const last = points.at(-1)
  if (last) layer.append(svg('path', {d: path([last,[last[0],last[1],0]]), stroke: 'var(--bt-warning)', 'stroke-dasharray': '2 4'}))
  scene.replaceChildren(layer)
}

const routeColors = {candidate:'var(--bt-success)', blocked:'var(--bt-error)', unknown:'var(--bt-muted)'}
const routeNames = {candidate:tr('이동 가능 후보'), blocked:tr('차단'), unknown:tr('미확인')}

function movement({h, button, hook, read, ask}, command, select) {
  const heights = h('div', {class:'bt-segments',role:'group','aria-label':tr('팔 높이')})
  const rows = h('div', {class:'reach-grid'}), detail = h('p', {class:'hint',role:'status'})
  const table = h('div', {class:'reach-scroll'},rows)
  const obstacle = h('select',{class:'bt-field','aria-label':tr('추정 장애물'),onchange:preview})
  const apply = button(tr('금지 구역으로 추가'), () => {
    const box = data.obstacles[Number(obstacle.value)]
    if (!box) return
    ask(tr('금지 구역으로 추가할까요?'), tr`중심 ${[box.x,box.y,box.z].join(', ')} mm, 한 변 50 mm예요. 보호를 켜면 이 구역과 겹치는 동작을 막아요.`, tr('구역 추가'), () => command('confirm',{box}))
  })
  const advice = h('p',{class:'hint'})
  const pick = h('div',{class:'bt-stack'},h('div',{class:'bt-row'},obstacle,apply),advice)
  let key, data, rise = 0, selected
  function preview() {
    const {status} = read(), s = status?.space
    const index = obstacle.value === '' ? -1 : Number(obstacle.value)
    const box = data?.obstacles[index]
    select(selected,index)
    apply.disabled = !box || status?.body.state !== 'resting' || !!s?.phase || s?.boxes.length >= 12 || s?.boxes.some(b => ['x','y','z','w','d','h'].every(k => b[k] === box[k]))
    advice.textContent = status?.body.state !== 'resting' ? tr('먼저 팔을 눕혀 주세요') : s?.guard ? tr('확인한 구역만 보호에 사용해요. 지도와 별도로 저장돼요.') : tr('보호가 꺼져 있어요. 금지 구역은 보호를 켜야 적용돼요.')
  }
  function show() {
    heights.replaceChildren(...[...new Set(data.routes.map(p=>p.rise))].map(n => h('button', {type:'button','aria-pressed':String(rise===n), onclick:()=>{rise=n;show()}}, `${n}%`)))
    const routes = data.routes.filter(p=>p.rise===rise)
    const angles = [...new Set(routes.map(p=>p.yaw))].reverse()
    const cells = [h('span',{},'°'), ...angles.map(a=>h('span',{},String(a)))]
    rows.style.gridTemplateColumns = `38px repeat(${angles.length},minmax(33px,1fr))`
    function choose(p) {
      selected = p
      for (const b of rows.querySelectorAll('button')) b.setAttribute('aria-pressed',String(b.dataset.pose===`${p.yaw},${p.pitch}`))
      detail.textContent = tr`좌우 ${p.yaw}° · 상하 ${p.pitch}° · 높이 ${p.rise}% · ${routeNames[p.state]}`
      preview()
    }
    for (const pitch of new Set(routes.map(p=>p.pitch))) {
      cells.push(h('span',{},String(pitch)))
      for (const p of routes.filter(p=>p.pitch===pitch).reverse()) {
        const label = tr`좌우 ${p.yaw}° · 상하 ${p.pitch}° · 높이 ${p.rise}% · ${routeNames[p.state]}`
        cells.push(h('button',{type:'button',class:p.state,'data-pose':`${p.yaw},${p.pitch}`,'aria-label':label,title:label,onclick:()=>choose(p)}, {candidate:'○',blocked:'×',unknown:'?'}[p.state]))
      }
    }
    rows.replaceChildren(...cells)
    selected = undefined
    detail.textContent = tr('칸을 누르면 위 지도에서 예상 자세를 점선으로 볼 수 있어요. 실제 팔은 움직이지 않아요.')
    preview()
  }
  const section = h('div',{class:'bt-stack reach'},
    h('div',{class:'bt-row bt-between'},h('h2',{},tr('이동 범위')),h('div',{class:'bt-row'},h('span',{class:'hint'},tr('팔 높이')),heights)),
    h('div',{class:'bt-row reach-key'},...Object.keys(routeNames).map(k=>h('span',{class:k},`${{candidate:'○',blocked:'×',unknown:'?'}[k]} ${routeNames[k]}`))),
    h('p',{class:'hint'},tr('가로는 좌우, 세로는 상하 각도예요. 정면에서 각 자세까지 팔과 폰이 지나갈 경로를 계산해요. 후보도 충돌할 수 있어요.')),
    table,detail,pick)
  hook('status',()=>{
    const next = read().status?.space?.review
    section.hidden = !next
    const current = JSON.stringify(next)
    if (key===current) { if(next) preview(); return }
    key=current
    data=next
    selected=undefined
    if (!data) {select(undefined,-1);return}
    if (!data.routes.some(p=>p.rise===rise)) rise=0
    pick.hidden=!data.obstacles.length
    obstacle.replaceChildren(h('option',{value:''},tr`추정 장애물 ${data.obstacles.length}칸`), ...data.obstacles.map((b,i)=>h('option',{value:String(i)},`#${i+1}  (${b.x}, ${b.y}, ${b.z}) mm`)))
    show()
  })
  return section
}

function diagram(ui, command) {
  const {h, button, pad, hook, read} = ui
  let [yaw, pitch] = presets[0], zoom = 1, drag, last
  let preview, picked = -1
  const scene = svg('svg', {class: 'space-scene', role: 'img', tabindex: 0, 'aria-describedby': 'space-help'}), count = h('span'), faces = h('span')
  const canvas = h('canvas', {'aria-hidden': 'true'})
  const render = armView(canvas, () => { last = undefined; draw() })
  const views = [tr('입체'), tr('위에서'), tr('옆에서'), tr('정면')]
  const controls = h('div', {class: 'bt-segments', role: 'group', 'aria-label': tr('보는 방향')}, views.map((name,i) =>
    h('button', {type: 'button', onclick: () => reset(i)}, name)))
  function reset(i) { [yaw,pitch] = presets[i]; zoom = 1; draw() }
  function orbit(dx,dy) {
    yaw = (yaw+dx+360)%360
    pitch = Math.max(0, Math.min(90, pitch+dy))
    draw()
  }
  function magnify(factor) { zoom = Math.max(.5, Math.min(6, zoom*factor)); draw() }
  const out = button('−', () => magnify(.8)), more = button('+', () => magnify(1.25))
  out.setAttribute('aria-label', tr('축소'))
  more.setAttribute('aria-label', tr('확대'))
  const fit = button(tr('전체 보기'), () => reset(0)), scale = h('span')
  scene.onpointerdown = e => {
    if (!e.isPrimary || e.button !== 0) return
    scene.setPointerCapture(e.pointerId)
    drag = e
  }
  scene.onpointermove = e => {
    if (drag?.pointerId !== e.pointerId) return
    orbit((e.clientX-drag.clientX)*.5, (e.clientY-drag.clientY)*.5)
    drag = e
  }
  scene.onlostpointercapture = () => { drag = null }
  scene.addEventListener('wheel', e => {
    if (e.ctrlKey || e.metaKey) return
    e.preventDefault()
    magnify(Math.exp(-Math.sign(e.deltaY)*.12))
  }, {passive: false})
  scene.onkeydown = e => {
    const dirs = {ArrowLeft: [-10,0], ArrowRight: [10,0], ArrowUp: [0,10], ArrowDown: [0,-10]}
    if (!dirs[e.key]) return
    e.preventDefault()
    orbit(...dirs[e.key])
  }
  function draw() {
    const {arm = [], frames = [], points = [], landmarks = [], boxes = [], coverage = [], review} = read().status?.space || {}
    const key = JSON.stringify([yaw, pitch, zoom, scene.clientWidth, scene.clientHeight, frames, points, landmarks, boxes, coverage,review?.free,preview,picked])
    if (last === key) return
    last = key
    const view = presets.findIndex(([a,b]) => yaw === a && pitch === b)
    for (const [i,b] of [...controls.children].entries()) b.setAttribute('aria-pressed', String(view === i))
    scale.textContent = `${Math.round(zoom*100)}%`
    out.disabled = zoom <= .5
    more.disabled = zoom >= 6
    count.textContent = tr`주변 추정점 ${landmarks.length}개`
    faces.textContent = tr`최근 얼굴 위치 ${points.length}개`
    const head = arm.length ? tr`폰 위치 (X, Y, Z) ${arm.at(-1).map(Math.round).join(', ')} mm` : tr('팔 위치 대기 중')
    scene.setAttribute('aria-label', [views[view] || views[0], head, faces.textContent, count.textContent, `${tr('금지 구역')} ${boxes.length}`].join(' · '))
    plot(scene, {arm, frames, points, landmarks, boxes, coverage,review,preview,picked}, {yaw, pitch, zoom}, render)
  }
  hook('status', draw)
  const resize = new ResizeObserver(() => scene.isConnected ? draw() : resize.disconnect())
  resize.observe(scene)
  const source = h('span', {class: 'hint', role: 'status'})
  hook('status', () => {
    const s = read().status?.space
    const label = s?.loaded ? tr('저장된 지도') : s?.landmarks?.length ? tr('최근 스캔') : ''
    if (source.textContent !== label) source.textContent = label
  })
  return pad(null, h('div', {class: 'bt-row bt-between'}, h('div', {class: 'bt-row'}, h('h2', {}, tr('팔과 주변')), source), controls), h('div', {class:'space-model'}, scene, canvas),
    h('div', {class: 'bt-row bt-between space-tools'}, h('span', {id: 'space-help', class: 'hint'}, tr('드래그나 방향키로 회전 · 휠로 확대·축소')), h('div', {class: 'bt-row'}, out, scale, more, fit)),
    h('div', {class: 'bt-row space-key'}, h('span', {}, tr('팔과 폰')), faces, count, h('span', {}, tr('금지 구역')), h('span', {}, tr('관측 방향')), h('span', {}, tr('미관측'))),
    h('div',{class:'bt-row reach-key'},h('span',{class:'hit'},tr('추정 장애물')),h('span',{class:'candidate'},tr('빈 공간 추정')),h('span',{class:'unknown'},tr('나머지는 미확인'))),
    h('p', {class: 'hint'}, tr('받침 기준 · X 앞쪽, Y 왼쪽, Z 위쪽 · 격자 한 칸 100 mm')),
    movement(ui,command,(route,index)=>{if (preview!==route || picked!==index) {preview=route;picked=index;draw()}}))
}

function zones({h, button, line, pad, hook, read}, command) {
  const list = h('div', {'aria-live': 'polite'}), add = h('button', {class: 'bt-button', type: 'submit'}, tr('구역 추가'))
  const fields = ['x','y','z','w','d','h'].map((name,i) => h('input', {name, type: 'number', class: 'bt-field', required: true, min: i >= 3 ? 1 : -1500, max: i >= 3 ? 2000 : 1500}))
  const row = (label, i) => h('fieldset', {class: 'space-fields'}, h('legend', {}, label),
    fields.slice(i,i+3).map((field,j) => h('label', {class: 'label'}, 'XYZ'[j], field)))
  const form = h('form', {class: 'space-form', onsubmit: e => {
    e.preventDefault()
    if (!add.disabled) command('add', {box: Object.fromEntries(fields.map(f => [f.name, f.valueAsNumber]))})
  }}, row(tr('중심 좌표 (mm)'), 0), row(tr('축별 전체 길이 (mm)'), 3), add)
  let last
  hook('status', () => {
    const {status} = read(), boxes = status?.space?.boxes || []
    const key = JSON.stringify(boxes)
    if (last !== key) {
      last = key
      list.hidden = !boxes.length
      list.replaceChildren(...boxes.map(({x,y,z,w,d,h},index) => {
        const remove = button(tr('지우기'), () => command('remove', {index}))
        remove.setAttribute('aria-label', tr`금지 구역 ${index+1} 지우기`)
        return line(`#${index+1}  (${x}, ${y}, ${z}) mm`, `${w} × ${d} × ${h} mm`, remove)
      }))
    }
    const locked = !status?.space || status.body.state !== 'resting'
    add.disabled = locked || boxes.length >= 12
    for (const b of list.querySelectorAll('button')) b.disabled = locked
  })
  return pad(tr('금지 구역'), h('p', {class: 'hint'}, tr('받침 기준 · X 앞쪽, Y 왼쪽, Z 위쪽 · 격자 한 칸 100 mm')), list, form)
}

function observer({h, button, line, pad, hook, read, send, toast, go}, command) {
  const state = h('b', {role: 'status'}), cells = h('div', {class: 'space-cells', role: 'img'}), phonesBox = h('div')
  const refresh = button(tr('다시 찾기'), () => send({t: 'phones'}))
  const disconnect = button(tr('연결 끊기'), () => command('disconnect'))
  const pair = button(tr('기기와 연결'), () => go('device'))
  let last
  function update() {
    const {status, phones, setup} = read(), s = status?.space, mode = s?.observer || 'off'
    const active = mode !== 'off', paired = !!setup?.serial, resting = s && status.body.state === 'resting'
    const text = observers[mode] || observers.waiting
    if (state.textContent !== text) state.textContent = text
    disconnect.hidden = !active
    disconnect.disabled = !resting
    pair.hidden = active || paired
    refresh.hidden = active || !paired
    cells.hidden = s?.cells?.length !== 48 || !['learning', 'clear', 'blocked'].includes(mode)
    if (!cells.hidden) {
      if (!cells.childElementCount) cells.replaceChildren(...s.cells.map(() => h('i')))
      s.cells.forEach((v,i) => cells.children[i].classList.toggle('marked', !!v))
      cells.setAttribute('aria-label', tr`48칸 중 ${s.cells.filter(Boolean).length}칸에 변화가 있어요`)
    }
    phonesBox.hidden = active
    if (active) return
    const key = JSON.stringify([setup?.serial, setup?.linked, phones])
    if (last !== key) {
      last = key
      const others = phones?.filter(p => p.serial && !p.serial.includes(':') && !p.serial.includes('_adb-tls-connect') && p.serial !== setup?.serial && p.serial !== setup?.linked)
      if (!paired || !others?.length) phonesBox.replaceChildren(h('p', {class: 'hint'}, !paired ? tr('먼저 USB로 주 폰을 페어링하세요.') : !phones ? tr('폰을 찾는 중이에요…') : tr('다른 Android 폰을 USB로 연결하고 다시 찾아보세요.')))
      else phonesBox.replaceChildren(...others.map(({model, serial, ready, app},i) => {
        const title = `${i+1}. ${model && !model.includes(serial) ? model : tr('보조 폰')}`
        const install = () => { toast(tr('폰에 앱을 보내는 중이에요')); send({t: 'install', serial}) }
        return line(title, !ready && tr('폰 화면에서 USB 디버깅을 허용해 주세요'), ready && (app ? button(tr('보조 폰으로 연결'), () => command('observer', {serial})) : button(tr('앱 설치'), install)))
      }))
    }
    for (const b of phonesBox.querySelectorAll('button')) b.disabled = !resting || !s.enabled || !status.phone || !!setup?.pairing
  }
  hook('setup', update)
  hook('status', update)
  send({t: 'phones'})
  return pad(null, h('div', {class: 'bt-row bt-between'}, h('h2', {}, tr('보조 폰')), state, pair, refresh, disconnect),
    h('div', {class: 'bt-row space-observer'}, cells, h('p', {class: 'hint'}, tr('선택 사항이에요. 감지를 켠 뒤 보조 폰에서 카메라를 허용하고 팔이 지나가지 않는 구역을 비추세요. 색칠된 칸은 배경이 달라진 곳이에요.'))), phonesBox)
}

export function spacePage(ui) {
  const {h, button, line, card, pad, hook, read, send, ask} = ui
  const command = (action, data) => send({t: 'space', do: action, ...data})
  const reason = h('b', {role: 'status'}), distance = h('span'), mode = h('span'), version = h('p', {class: 'hint'})
  const resume = button(tr('추적 재개'), () => command('reset'), 'bt-primary')
  const held = h('b', {role: 'status'})
  const notice = h('div', {class: 'warn bt-row bt-between'}, held, resume)
  const monitor = button('', () => command(read().status.space.enabled ? 'disable' : 'enable'))
  const guard = button('', () => command(read().status.space.guard ? 'monitor' : 'guard'))
  const manual = button(tr('수동 스캔'), () => ask(tr('손으로 팔을 움직여 스캔할까요?'),
    tr('팔과 폰을 계속 받치세요. 모터 꺼짐을 확인한 뒤에만 천천히 움직이세요. 손으로 움직일 때는 보호 기능이 팔을 멈출 수 없어요. 스캔 중에만 폰에서 특징점을 받아요.'),
    tr('팔을 받쳤어요. 시작'), () => { if (manual.isConnected && !manual.disabled) command('manual') }))
  const scan = button(tr('자동 스캔'), () => ask(tr('팔을 움직여 스캔할까요?'),
    tr('감지와 보호를 켜고 계속 유지해요. 팔이 정면으로 이동한 뒤 좌우 최대 15°, 상하 최대 7° 움직여요. 팔이 지나갈 길과 주변 30 cm를 비우고 케이블 여유를 확인하세요. 얼굴은 60 cm 이상 떨어져 주세요.'),
    tr('주변을 비웠어요. 시작'), () => { if (scan.isConnected && !scan.disabled) command('auto') }), 'bt-primary')
  const finish = button(tr('스캔 완료'), () => ask(tr('팔을 내려놓았나요?'),
    tr('처음처럼 팔을 접어 안정적으로 내려놓고 손을 떼세요. 완료하면 세우기 잠금이 풀려요. 모터는 꺼진 채로 있어요.'),
    tr('내려놓았어요. 완료'), () => { if (finish.isConnected && !finish.hidden) command('finish') }), 'bt-primary')
  const cancel = button(tr('스캔 취소'), () => command('cancel'))
  const hint = h('p', {class:'hint'}), activity = h('span', {class:'hint'})
  const save = button(tr('지도 저장'), () => command('save'))
  const load = button(tr('지도 불러오기'), () => command('load'))
  const clear = button(tr('스캔 기록 지우기'), () => {
    if (!read().status.space.saved) return command('clear')
    ask(tr('저장된 지도도 지울까요?'), tr('최근 스캔과 이 Mac에 저장된 지도를 함께 지워요. 금지 구역은 남아요.'), tr('지우기'),
      () => { if (clear.isConnected && !clear.disabled) command('clear') })
  })
  const coverage = h('div', {class: 'space-coverage', role: 'img'}, Array.from({length: 9}, () => h('i')))
  const scanState = h('b', {role: 'status'})
  hook('status', () => {
    const {status, setup, settings} = read(), s = status?.space, body = status?.body
    const resting = body?.state === 'resting', standing = body?.state === 'standing'
    const online = status?.phone && s?.version >= 19, ready = online && s.ready, clearNow = ready && s.reason === 'clear'
    const manualCapture = s?.phase === 'manual' && s.version >= 20
    const text = manualCapture ? phases.manual : s ? reasons[s.reason] || reasons.waiting : tr('확인하는 중…')
    if (reason.textContent !== text) reason.textContent = text
    reason.className = 'dot ' + (s?.guard && !ready ? 'off' : clearNow ? 'on' : s?.enabled ? 'wait' : '')
    distance.textContent = s?.enabled && online && (s.ready || !['waiting','stale'].includes(s.reason)) ? [s.cm > 0 ? tr`얼굴까지 약 ${s.cm} cm` : tr('얼굴 안 보임'), s.near && s.reason !== 'near' && reasons.near, s.approach && s.reason !== 'approach' && reasons.approach].filter(Boolean).join(' · ') : ''
    mode.textContent = manualCapture ? tr('모터 꺼짐') : s?.guard ? tr('보호 켜짐') : s?.enabled ? tr('감지만 켜짐') : ''
    version.textContent = !status?.phone || !s?.version ? tr('마주 앱 v19 이상을 쓰는 Android 폰의 연결을 기다려요.') : !online ? tr('주 폰의 마주 앱을 v19 이상으로 업데이트하세요.') : ''
    version.hidden = !version.textContent
    notice.hidden = !s?.held
    const instruction = spaceWarning(status)
    if (held.textContent !== instruction) held.textContent = instruction
    resume.disabled = !online || s.resume !== 'ready'
    monitor.textContent = s?.enabled ? tr('감지 끄기') : tr('감지 켜기')
    monitor.disabled = !s || !!s.phase || s.guard || (s.enabled ? !resting : !online || !(resting || standing))
    guard.textContent = s?.guard ? tr('보호 끄기') : tr('보호 켜기')
    guard.disabled = !s || !!s.phase || (s.guard ? !resting : !(s.enabled && ready && (resting || standing)))
    const busy = !!s?.phase, hand = s?.phase === 'manual' || s?.phase === 'park'
    const available = online && !setup?.pairing && !s.held && !body.hot && !busy
    manual.disabled = !available || !resting
    scan.disabled = !available || !(resting || standing) || body.asleep || !s.level || settings.screen === 'portrait' || !setup?.signs
    manual.hidden = scan.hidden = busy
    finish.hidden = !hand
    cancel.hidden = !s?.scanning
    const progress = phases[s?.phase] || (emptyScan[s?.outcome] ? tr('3D 추정점 없음') : s?.outcome === 'done' ? tr('스캔 완료') : s?.outcome ? tr('스캔 중단') : tr('공간 스캔'))
    if (scanState.textContent !== progress) scanState.textContent = progress
    activity.textContent = s?.scanning && !s.receiving ? tr('센서 신호 대기 중') : s?.samples ? tr`수신 ${s.samples}회 · 특징점 ${s.features}개 · 3D 추정점 ${s.landmarks.length}개` : ''
    let help
    if (hand) {
      if (s.phase === 'park') help = tr('수집을 멈췄어요. 팔을 받쳐 내려놓은 뒤 스캔 완료를 누르세요.')
      else if (!s.level) help = tr('폰을 가로로 돌리면 다시 기록해요.')
      else if (!s.receiving) help = tr('팔과 폰을 받치고 수신 횟수가 올라갈 때까지 기다리세요.')
      else help = [tr('모터 꺼짐'), tr('팔과 폰을 계속 받치세요.'), !s.features ? emptyScan.no_features : !s.landmarks.length ? emptyScan.no_depth : tr('3D 추정점을 남기려면 지도 저장을 누르세요.')].join(' · ')
    }
    else if (busy) help = tr('팔과 케이블에서 떨어져 주세요. 위험하거나 신호가 끊기면 스캔을 중단해요.')
    else if (!online) help = version.textContent
    else if (setup?.pairing) help = tr('먼저 USB로 주 폰을 페어링하세요.')
    else if (s.held && s.stop.cause !== 'review') help = s.stop.phase && s.resume !== 'lower' ? tr('추적 재개를 누르면 얼굴을 따라가요. 스캔은 새로 시작해야 해요.') : tr('새로 스캔하려면 먼저 팔을 눕혀 주세요.')
    else if (body.hot) help = tr('모터가 뜨거워요. 식으면 다시 설 수 있어요')
    else if (!standing && !resting) help = body.note || tr('팔 연결과 방향 확인을 마치고 폰을 가로로 두세요.')
    else if (s.version < 21) help = tr('스캔 중 보호 신호가 늦지 않도록 폰에서 새 버전 설치를 눌러 빌드 21로 업데이트하세요.')
    else if (emptyScan[s.outcome]) help = emptyScan[s.outcome]
    else if (s.outcome === 'stale') help = tr('연결과 카메라 권한을 확인하고 폰을 가로로 두세요.')
    else if (s.outcome === 'zone') help = tr('스캔 경로에 금지 영역이 있어요.')
    else if (s.outcome === 'done') help = s.landmarks.length ? tr('3D 추정점을 남기려면 지도 저장을 누르세요.') : tr('추정점이 없어요. 밝고 무늬가 있는 곳에서 천천히 다시 시도하세요.')
    else if (s.outcome && reasons[s.outcome]) help = reasons[s.outcome]
    else if (body.asleep || !s.level || settings.screen === 'portrait' || !setup?.signs) help = tr('자동 스캔은 팔의 방향 확인을 마치고 깨어 있는 가로 화면에서 시작하세요.')
    else help = standing ? tr('자동 스캔은 지금 시작할 수 있어요. 손으로 움직이려면 먼저 눕히기를 누르세요.') : tr('수동은 손으로 움직이고, 자동은 팔이 스스로 일어나 주변을 살펴요.')
    if (hint.textContent !== help) hint.textContent = help
    save.disabled = !s?.landmarks?.length || busy
    load.disabled = !s?.saved || busy
    clear.disabled = !s || busy || !(s.saved || s.coverage?.some(Boolean) || s.points?.length || s.landmarks?.length)
    const sectors = s?.coverage || []
    for (let i = 0; i < 9; i++) coverage.children[i].classList.toggle('marked', !!sectors[i])
    coverage.setAttribute('aria-label', tr`9방향 중 ${sectors.filter(Boolean).length}방향에서 신호를 받았어요`)
  })
  return [h('div', {class: 'bt-stack space-page'}, notice,
    pad(null, h('div', {class:'bt-row bt-between'}, h('div', {class:'bt-row'}, scanState, activity), h('div', {class:'bt-row'}, manual, scan, cancel, finish)), hint,
      h('div', {class: 'space-sectors'}, coverage, h('div', {class: 'bt-row bt-between hint'}, ['−45°', tr('관측 방향'), '+45°'].map(angle => h('span', {}, angle))))),
    diagram(ui,command),
    pad(null, h('div', {class: 'bt-row'}, save, load, clear), h('p', {class: 'hint'}, tr('지도에는 추정점, 관측 방향, 카메라 위치와 관절 각도를 저장해요.')),
      h('p', {class: 'hint'}, tr('색칠된 방향은 센서가 향한 곳이에요. 빈 공간이라는 뜻은 아니에요. 왼쪽으로 돌면 각도가 커져요.'))),
    card(h('div', {class: 'bt-row space-summary'}, reason, distance, mode, version),
      line(tr('공간 감지'), tr('주 폰 하나로 거리를 추정해요. 감지만 켜면 동작을 멈추지 않아요. 이미지는 저장하거나 보내지 않아요.'), monitor),
      line(tr('추적 일시 정지'), tr('보호를 켜면 위험하거나 신호가 끊길 때 추적을 멈추고 세우기를 막아요. 위험이 사라지면 직접 재개하세요.'), guard),
      h('p', {class: 'hint space-note'}, tr('감지와 보호를 끄거나 금지 구역을 바꾸려면 팔을 눕히세요.'))),
    h('p', {class: 'warn'}, tr('보호를 켜면 일어날 경로를 확인하고 올라가다가도 위험을 감지하면 멈춰요. 수동·보호 동작으로 누울 때는 멈추지 않아요. 비상 정지는 보장되지 않으니 이동 경로를 항상 비워 주세요.')),
    zones(ui, command), observer(ui, command))]
}
