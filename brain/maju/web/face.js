// 폰의 FaceMoods.kt와 같은 값. 콘솔 미리보기에 필요한 것만 옮겼다.
const base = {w: 1, h: 1, slant: 0, smile: 0, lid: 0, low: 0, gx: 0, gy: 0, pupil: 1, slit: .2, left: 0, right: 0, squeeze: 0, odd: 0, pink: 0, heat: 0,
  blush: 0, heart: 0, spiral: 0, tears: 0, sweat: 0, stars: 0, snore: 0, dots: 0}
const MOODS = {
  neutral: {}, happy: {w: 1.08, h: .9, smile: .5, slit: .55}, love: {w: 1.12, smile: .34, slit: .8, pink: 1, heart: 1, blush: .7},
  surprised: {w: 1.12, h: 1.2, pupil: .62, slit: 0}, sad: {w: .95, h: .85, slant: -.32, lid: .1, gy: .4, pupil: 1.1, slit: .7},
  angry: {h: .8, slant: .36, lid: .04, pupil: .85, slit: 0}, thinking: {w: .95, h: .76, lid: .1, gx: .4, gy: -.75, odd: .16, dots: 1},
  sleepy: {h: .6, slant: -.14, lid: .4, gy: .35, slit: .4, odd: -.16, snore: 1}, excited: {w: 1.14, h: 1.1, smile: .2, pupil: 1.2, slit: 1, stars: 1},
  shy: {w: .9, h: .74, smile: .3, gx: -.6, gy: .5, slit: .7, blush: 1}, dizzy: {h: .95, spiral: 1}, wink: {w: 1.05, h: .95, smile: .26, right: 1, slit: .6},
  bored: {w: 1.02, h: .72, lid: .5, gx: .6, gy: .1}, suspicious: {w: 1.06, h: .62, slant: .1, lid: .28, low: .16, odd: -.3, gx: .5, pupil: .85, slit: 0},
  proud: {w: 1.08, h: .95, left: 1, right: 1, stars: .45}, cry: {h: .92, slant: -.3, lid: .08, low: .12, gy: .1, pupil: 1.2, slit: .9, tears: 1},
  hot: {h: .66, slant: -.24, lid: .3, gy: .3, heat: 1, sweat: 1, slit: .3}, asleep: {h: .8, left: -1, right: -1, snore: 1}, flinch: {w: 1.05, h: .8, squeeze: 1}}
const STYLES = {
  round: {color: '#f0eefb', wide: .96, tall: 1.22}, dot: {color: '#59e3ff', wide: 1.05, tall: 1.2},
  line: {color: '#eceaf8', wide: 1, tall: 1.2}, cat: {color: '#ffd34f', wide: 1.3, tall: 1.2}, big: {color: '#fbfaff', wide: 1.28, tall: 1.28}}
// 콘솔에서 만든 얼굴의 기본값. 뜻은 maju/faces.py와 같다.
export const BLANK = {color: '#f0eefb', dark: '#17161d', wide: .96, tall: 1.22, corner: .36, gap: 1.12, tilt: 0, pupil: 0, shine: false, cheeks: false, brow: 'none', mouth: 'none'}
const LONG = {blink: 190, double_blink: 460, wink: 620, roll: 1200, look_around: 2100, squint: 1000, widen: 800, bounce: 1000, shake: 700, sparkle: 1800, hearts: 2200, tears: 2600}
const still = matchMedia('(prefers-reduced-motion: reduce)')
const TAU = Math.PI * 2

export class Face {
  constructor(canvas, {style = 'round', mood = 'neutral', still: fixed = false} = {}) {
    Object.assign(this, {canvas, style, fixed, now: {...base, ...MOODS[mood]}, mood, until: Infinity, asleep: false, hot: false, look: [0, 0], eye: [0, 0], motion: '', began: 0,
      blinkAt: performance.now() + 1500 + Math.random() * 3000, last: 0})
    this.ctx = canvas.getContext('2d')
    this.draw = this.draw.bind(this)
    this.seen = new IntersectionObserver(([e]) => { this.visible = e.isIntersecting; this.wake() })
    this.seen.observe(canvas)
    this.size = new ResizeObserver(() => this.wake())
    this.size.observe(canvas)
  }
  stop() { this.seen.disconnect(); this.size.disconnect(); cancelAnimationFrame(this.frame); this.visible = false }
  feel(mood, ms = 9000) { if (MOODS[mood]) { this.mood = mood; this.until = performance.now() + ms; this.wake() } }
  play(name) { if (LONG[name]) { this.motion = name; this.began = performance.now(); this.wake() } }
  set(values) { Object.assign(this, values); this.wake() }
  wake() { cancelAnimationFrame(this.frame); if (this.visible) this.frame = requestAnimationFrame(this.draw) }
  draw(t) {
    if (!this.canvas.isConnected) return this.stop()
    const {canvas, ctx} = this, ratio = Math.min(devicePixelRatio, 2), W = canvas.clientWidth, H = canvas.clientHeight
    if (!W || !H) return
    if (canvas.width !== Math.round(W * ratio) || canvas.height !== Math.round(H * ratio)) { canvas.width = Math.round(W * ratio); canvas.height = Math.round(H * ratio) }
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0)
    ctx.clearRect(0, 0, W, H)
    if (t > this.until) { this.mood = 'neutral'; this.until = Infinity }
    const calm = still.matches || this.fixed, dt = Math.min((t - this.last) / 1000, .1), goal = {...base, ...MOODS[this.hot ? 'hot' : this.asleep ? 'asleep' : this.mood]}
    this.last = t
    for (const k in base) this.now[k] += (goal[k] - this.now[k]) * (calm ? 1 : 1 - Math.exp(-11 * dt))
    for (const i of [0, 1]) this.eye[i] += (this.look[i] - this.eye[i]) * (calm ? 1 : 1 - Math.exp(-9 * dt))
    const p = {...this.now}, s = Math.min(H * .34, W * .17)
    let shut = 0, dx = 0, dy = 0, k = this.motion ? (t - this.began) / LONG[this.motion] : 2
    if (k > 1) this.motion = ''
    else {
      const wave = Math.sin(k * Math.PI)
      if (this.motion === 'blink') shut = wave
      if (this.motion === 'double_blink') shut = Math.abs(Math.sin(k * TAU))
      if (this.motion === 'wink') p.right = Math.max(p.right, wave > .3 ? 1 : 0)
      if (this.motion === 'roll') { p.gx += Math.sin(k * TAU) * 1.2; p.gy -= wave * 1.2 }
      if (this.motion === 'look_around') p.gx += Math.sin(k * TAU) * 1.4
      if (this.motion === 'squint') { p.lid += wave * .3; p.low += wave * .25 }
      if (this.motion === 'widen') { p.w += wave * .12; p.h += wave * .2 }
      if (this.motion === 'bounce') dy = -Math.abs(Math.sin(k * TAU)) * s * .25
      if (this.motion === 'shake') dx = Math.sin(k * TAU * 3) * s * .18 * (1 - k)
      if (this.motion === 'sparkle') p.stars = Math.max(p.stars, wave)
      if (this.motion === 'hearts') { p.heart = Math.max(p.heart, wave > .2 ? 1 : 0); p.pink = Math.max(p.pink, wave) }
      if (this.motion === 'tears') p.tears = Math.max(p.tears, wave)
    }
    if (!calm && t > this.blinkAt) { if (!this.motion && !this.asleep) { this.motion = 'blink'; this.began = t } this.blinkAt = t + 2500 + Math.random() * 4000 }
    if (this.style?.kind) { this.pack(ctx, W, H, p, shut, dx, dy, t); if (!calm) this.frame = requestAnimationFrame(this.draw); return }
    const mine = typeof this.style === 'object' ? {...BLANK, ...this.style} : null, kind = mine || STYLES[this.style] || STYLES.round, apart = s * (mine ? mine.gap : Math.max(1.12, kind.wide * .92))
    const gx = (p.gx + this.eye[0]) * s * .2, gy = (p.gy + this.eye[1]) * s * .16
    const color = p.heat > .5 ? '#ff5a1f' : p.pink > .5 ? '#ff7aa8' : kind.color
    if (this.style === 'dot') this.board(ctx, W, H, s, apart, p, shut, gx + dx, gy + dy, color)
    else for (const side of [-1, 1]) {
      ctx.save()
      ctx.translate(W / 2 + side * apart + gx + dx, H * .47 + gy + dy)
      if (mine) ctx.rotate(-mine.tilt * side)
      this.one(ctx, kind, p, side, s, shut, color, t, mine)
      ctx.restore()
    }
    if (mine) this.idle(ctx, mine, p, W / 2 + (gx + dx) * .8, H * .47 + gy + dy, s, apart, color)
    this.extra(ctx, p, W, H, s, apart, calm ? 400 : t)
    if (!calm) this.frame = requestAnimationFrame(this.draw)
  }
  // 그림으로 만든 얼굴. style은 {kind, face, art}이고 art는 불러온 그림이다. 폰의 PackFace.kt와 같은 규칙이다.
  pack(ctx, W, H, p, shut, dx, dy, t) {
    const {face: m, art} = this.style, mood = this.hot ? 'hot' : this.asleep ? 'asleep' : this.mood
    const cover = (img, x, y, w, h, fill = true) => { if (!img?.width) return; const k = (fill ? Math.max : Math.min)(w / img.width, h / img.height), a = img.width * k, b = img.height * k; ctx.drawImage(img, x + (w - a) / 2, y + (h - b) / 2, a, b) }
    ctx.fillStyle = m.back; ctx.fillRect(0, 0, W, H); cover(art[m.backdrop], 0, 0, W, H)
    const gx = p.gx + this.eye[0], gy = p.gy + this.eye[1]
    if (m.kind === 'full') {
      const look = m.moods[mood] || (mood === 'asleep' && m.moods.sleepy) || m.moods.neutral, list = shut > .5 && look.blink || look.image, img = art[list[Math.floor(t * look.fps / 1000) % list.length]]
      const big = Math.max(W / (img?.width || 1), H / (img?.height || 1)), tight = Math.min(W / (img?.width || 1), H / (img?.height || 1)), fill = m.fit === 'cover' && big < tight * 1.35, x = m.fit === 'cover' ? W * .025 : 0, y = m.fit === 'cover' ? H * .025 : 0
      return cover(img, -x + gx * x, -y + gy * y, W + x * 2, H + y * 2, fill)
    }
    const own = m.moods[mood] || {}, get = k => art[own[k]] || art[m.parts[k]], s = Math.min(H * .34, W * .17), kind = {wide: 1.35 * m.size * m.ratio, tall: 1.35 * m.size}
    const color = p.heat > .5 ? '#ff5a1f' : p.pink > .5 ? '#ff7aa8' : m.tint, sheet = this.sheet ||= document.createElement('canvas')
    for (const side of [-1, 1]) {
      const mine = art[own.eye], arch = side < 0 ? p.left : p.right, w = s * kind.wide * p.w, open = s * kind.tall * p.h, h = Math.max(open * (1 - shut * .93), 2)
      const closed = (side > 0 && get('closed_right')) || get('closed'), flip = (img, right, w, h) => { ctx.save(); if (side > 0 && !right) ctx.scale(-1, 1); ctx.drawImage(img, -w / 2, -h / 2, w, h); ctx.restore() }
      ctx.save(); ctx.translate(W / 2 + side * m.gap * s + gx * s * .2 + dx, H * .47 + gy * s * .16 + dy)
      if (closed && (shut > .7 || !mine && Math.abs(arch) > .5)) flip(closed, side > 0 && get('closed_right'), w, w * closed.height / closed.width)
      else if (!mine && (Math.abs(arch) > .5 || p.heart > .5 || p.spiral > .5 || p.squeeze > .5)) this.one(ctx, {...kind, color}, p, side, s, shut, color, t, null)
      else {
        const right = side > 0 && art[mine ? own.right : m.parts.right], eye = right || mine || art[m.parts.eye], pupil = mine ? art[own.pupil] : art[m.parts.pupil], wide = mine ? open * eye.width / eye.height : w
        if (!mine && m.lids) { const lid = p.lid + Math.abs(p.slant) * .5, tilt = p.slant * .5; ctx.beginPath(); ctx.moveTo(-w, -h / 2 + (lid + tilt * -side * -2) * h); ctx.lineTo(w, -h / 2 + (lid + tilt * -side * 2) * h); ctx.lineTo(w, h / 2 - p.low * h); ctx.lineTo(-w, h / 2 - p.low * h); ctx.closePath(); if (p.lid || p.slant || p.low) ctx.clip(); if (p.smile > .02) { ctx.beginPath(); ctx.rect(-w, -h, w * 2, h * 2); ctx.arc(0, h / 2 + w * .72 - p.smile * h * .72, w * .72, 0, TAU, true); ctx.clip() } }
        if (pupil) {
          sheet.width = eye.width; sheet.height = eye.height; const c = sheet.getContext('2d')
          c.save(); if (side > 0 && !right) { c.translate(eye.width, 0); c.scale(-1, 1) } c.drawImage(eye, 0, 0); c.restore()
          c.globalCompositeOperation = 'source-atop'; const a = pupil.width * p.pupil, b = pupil.height * p.pupil; c.drawImage(pupil, eye.width / 2 + gx * eye.width * m.gaze - a / 2, eye.height / 2 + gy * eye.height * m.gaze - b / 2, a, b)
          ctx.drawImage(sheet, -wide / 2, -h / 2, wide, h)
        } else flip(eye, right, wide, h)
      }
      ctx.restore()
    }
    const mouth = get('mouth'); if (mouth) { const k = s * kind.tall / art[m.parts.eye].height; ctx.drawImage(mouth, W / 2 - mouth.width * k / 2, H * .47 + s * kind.tall * p.h / 2 + s * .3 - mouth.height * k / 2, mouth.width * k, mouth.height * k) }
    this.extra(ctx, p, W, H, s, m.gap * s, t)
  }
  arch(ctx, s, w, up, color) {
    ctx.strokeStyle = color; ctx.lineWidth = s * .17; ctx.lineCap = 'round'; ctx.beginPath()
    ctx.ellipse(0, up * s * .2, w * .44, s * .42, 0, up > 0 ? Math.PI * 1.08 : Math.PI * .08, up > 0 ? Math.PI * 1.92 : Math.PI * .92)
    ctx.stroke()
  }
  idle(ctx, m, p, x, y, s, apart, color) {
    const half = s * m.tall * p.h / 2, low = y + half + s * .3, r = s * .2
    if (m.cheeks) { ctx.fillStyle = '#ff7aa0'; for (const side of [-1, 1]) { ctx.beginPath(); ctx.ellipse(x + side * (apart + s * m.wide * .42), y + half + s * .16, s * .2, s * .09, 0, 0, TAU); ctx.fill() } }
    ctx.strokeStyle = ctx.fillStyle = color; ctx.lineWidth = s * .07; ctx.lineCap = 'round'; ctx.beginPath()
    if (m.mouth === 'flat') { ctx.moveTo(x - r, low); ctx.lineTo(x + r, low); ctx.stroke() }
    if (m.mouth === 'smile') { ctx.ellipse(x, low - r * .1, r, r * .9, 0, Math.PI * .11, Math.PI * .89); ctx.stroke() }
    if (m.mouth === 'cat') for (const side of [-1, 1]) { ctx.beginPath(); ctx.ellipse(x + side * r * .62, low - r * .1, r * .62, r * .6, 0, Math.PI * .06, Math.PI * .94); ctx.stroke() }
    if (m.mouth === 'open') { ctx.ellipse(x, low + r * .05, r * .55, r * .65, 0, 0, TAU); ctx.fill() }
  }
  brow(ctx, m, p, side, s, w, h, color) {
    if (m.brow === 'none') return
    const x = w * .36, y = -h * (.5 - p.lid * .7) - w * .19, lift = p.slant * w
    ctx.strokeStyle = color; ctx.lineWidth = w * (m.brow === 'bold' ? .13 : .065); ctx.lineCap = 'round'; ctx.beginPath()
    ctx.moveTo(-side * x, y + lift * .55); ctx.quadraticCurveTo(0, y + lift * .075 - w * .08 * (1 - Math.abs(p.slant) * 2), side * x, y - lift * .4); ctx.stroke()
  }
  one(ctx, kind, p, side, s, shut, color, t, mine) {
    const arch = side < 0 ? p.left : p.right, w = s * kind.wide * p.w, h = Math.max(s * kind.tall * p.h * (1 + (side > 0 ? p.odd : 0)) * (1 - shut * .93), 2)
    if (Math.abs(arch) > .5 && mine && arch > 0) this.brow(ctx, mine, p, side, s, w, s * kind.tall * p.h, color)
    if (Math.abs(arch) > .5) return this.arch(ctx, s, s * Math.min(kind.wide, 1.1), Math.sign(arch), color)
    if (p.squeeze > .5) { ctx.strokeStyle = color; ctx.lineWidth = s * .17; ctx.lineCap = ctx.lineJoin = 'round'; ctx.beginPath(); ctx.moveTo(side * s * .35, -s * .35); ctx.lineTo(-side * s * .3, 0); ctx.lineTo(side * s * .35, s * .35); return ctx.stroke() }
    if (p.spiral > .5) { ctx.strokeStyle = color; ctx.lineWidth = s * .09; ctx.lineCap = 'round'; ctx.beginPath(); for (let a = 0; a < TAU * 2.6; a += .2) { const r = a / (TAU * 2.6) * s * .52, q = a + t / 260; ctx.lineTo(Math.cos(q) * r, Math.sin(q) * r) } return ctx.stroke() }
    if (p.heart > .5) { ctx.fillStyle = color; return heart(ctx, 0, 0, s * .62) }
    ctx.save()
    const lid = p.lid + Math.abs(p.slant) * .5, tilt = p.slant * .5, low = h / 2 - p.low * h
    ctx.beginPath(); ctx.moveTo(-w, -h / 2 + (lid + tilt * -side * -2) * h); ctx.lineTo(w, -h / 2 + (lid + tilt * -side * 2) * h); ctx.lineTo(w, low); ctx.lineTo(-w, low); ctx.closePath()
    if (p.lid || p.slant || p.low) ctx.clip()
    ctx.fillStyle = color; ctx.beginPath()
    if (mine) {
      ctx.roundRect(-w / 2, -h / 2, w, h, Math.min(w, h) * mine.corner); ctx.fill()
      if (mine.pupil > .05 && shut < .7) {
        const open = s * kind.tall * p.h, big = Math.min(w, open) * mine.pupil * .5 * (.6 + .4 * p.pupil), x = (this.eye[0] * .4 + p.gx) * w * .17, y = (this.eye[1] * .4 + p.gy) * open * .13 + (p.lid - p.low) * h * .3 - p.smile * h * .3
        ctx.save(); ctx.clip(); disc(ctx, x, y, big, mine.dark); if (mine.shine) disc(ctx, x - big * .36, y - big * .4, big * .28, '#fff'); ctx.restore()
      }
    }
    if (this.style === 'round') { ctx.roundRect(-w / 2, -h / 2, w, h, Math.min(w, h) * .36); ctx.fill() }
    if (this.style === 'cat') {
      ctx.save(); ctx.scale(side, 1); ctx.moveTo(-w * .42, h * .2); ctx.quadraticCurveTo(-w * .16, -h * .74, w * .46, -h * .16); ctx.quadraticCurveTo(w * .22, h * .78, -w * .42, h * .2); ctx.fill(); ctx.restore()
      ctx.fillStyle = '#000'; ctx.beginPath(); ctx.ellipse(0, 0, s * (.06 + .24 * p.slit), h * .36, 0, 0, TAU); ctx.fill()
      ctx.fillStyle = '#fff'; ctx.beginPath(); ctx.arc(-s * .13, -h * .2, s * .07, 0, TAU); ctx.fill()
    }
    if (this.style === 'big') {
      ctx.ellipse(0, 0, w / 2, h / 2, 0, 0, TAU); ctx.fill(); ctx.clip()
      const x = this.eye[0] * s * .1 + p.gx * s * .08, y = this.eye[1] * s * .08 + p.gy * s * .08
      disc(ctx, x, y, s * .43, p.heat > .5 ? '#a92b12' : p.pink > .5 ? '#d8346f' : '#6741d2'); disc(ctx, x, y + s * .16, s * .24, '#a283ff'); disc(ctx, x, y, s * .26 * p.pupil, '#000'); disc(ctx, x - s * .14, y - s * .17, s * .11, '#fff'); disc(ctx, x + s * .15, y + s * .14, s * .055, '#fff')
    }
    if (this.style === 'line') {
      ctx.strokeStyle = color; ctx.lineWidth = s * .075; ctx.ellipse(0, 0, w * .46, h * .46, 0, 0, TAU); ctx.stroke(); if (shut < .6) disc(ctx, this.eye[0] * s * .12 + p.gx * s * .1, this.eye[1] * s * .1 + p.gy * s * .1, s * .16 * p.pupil, color)
    }
    if (p.smile > .02) { ctx.fillStyle = '#000'; ctx.beginPath(); ctx.arc(0, h / 2 + w * .72 - p.smile * h * .72, w * .72, 0, TAU); ctx.fill(); if (this.style === 'line') { ctx.beginPath(); ctx.arc(0, h / 2 + w * .72 - p.smile * h * .72, w * .72, Math.PI * 1.27, Math.PI * 1.73); ctx.stroke() } }
    ctx.restore()
    if (mine) this.brow(ctx, mine, p, side, s, w, s * kind.tall * p.h, color)
    if (this.style === 'line') { ctx.strokeStyle = color; ctx.lineWidth = s * .06; ctx.lineCap = 'round'; ctx.beginPath(); const lift = p.slant * s * .3; ctx.moveTo(-w * .34, -s * .8 * p.h - lift * side * -1); ctx.quadraticCurveTo(0, -s * .9 * p.h, w * .34, -s * .8 * p.h - lift * side); ctx.stroke() }
  }
  board(ctx, W, H, s, apart, p, shut, gx, gy, color) {
    const step = Math.max(s * .165, 3), cols = Math.ceil(W / step / 2), up = Math.ceil(H * .47 / step), down = Math.ceil(H * .53 / step)
    for (let i = -cols; i <= cols; i++) for (let j = -up; j <= down; j++) {
      const X = i * step, Y = j * step, side = X < 0 ? -1 : 1, x = X - side * apart - gx, y = Y - gy
      const w = s * 1.05 * p.w, h = Math.max(s * 1.2 * p.h * (1 - shut), step), arch = side < 0 ? p.left : p.right, q = x / (w / 2)
      let on = Math.abs(q) <= 1 && Math.abs(y) <= h / 2 && !(Math.abs(q) > .72 && Math.abs(y) > h * .36)
      on &&= y > -h / 2 + (p.lid + Math.abs(p.slant) * .5 + p.slant * .5 * q * -side) * h && y < h / 2 - p.low * h
      if (p.smile > .1) on &&= y < h / 2 - p.smile * h * .75 * (1 - q * q)
      if (Math.abs(arch) > .5) on = Math.abs(q) < .95 && Math.abs(y + Math.sign(arch) * s * .28 * (1 - q * q * 1.6)) < step * .62
      if (p.heart > .5) { const a = x / (s * .55), b = -y / (s * .55) + .15; on = (a * a + b * b - .75) ** 3 - a * a * b ** 3 * 1.6 < 0 }
      if (p.spiral > .5) { const r = Math.max(Math.abs(x), Math.abs(y)) / step; on = r < 4.6 && Math.round(r) % 2 === 0 }
      if (p.squeeze > .5) on = Math.abs(Math.abs(y) - (x * side + s * .3) * .8) < step * .7 && Math.abs(x) < s * .4
      disc(ctx, W / 2 + X, H * .47 + Y, step * .38, on ? color : '#23232c')
    }
  }
  extra(ctx, p, W, H, s, apart, t) {
    const y = H * .47, out = apart + s * .85
    if (p.tears > .3 || p.sweat > .3) for (const side of [-1, 1]) { const k = (t / 1100 + (side > 0 ? .5 : 0)) % 1; ctx.globalAlpha = 1 - k; drop(ctx, W / 2 + side * (p.sweat > .3 ? out : apart), y + s * (p.sweat > .3 ? -.4 + k * .6 : .55 + k * .7), s * .12); ctx.globalAlpha = 1 }
    if (p.heat > .5) { ctx.fillStyle = '#ff7aa8'; ctx.beginPath(); ctx.roundRect(W / 2 - s * .13, y + s * .55, s * .26, s * (.28 + .06 * Math.sin(t / 110)), s * .12); ctx.fill() }
    if (p.blush > .4) { ctx.strokeStyle = '#ff7aa8'; ctx.lineWidth = s * .05; ctx.lineCap = 'round'; for (const side of [-1, 1]) for (const i of [-1, 0, 1]) { const x = W / 2 + side * apart + i * s * .15; ctx.beginPath(); ctx.moveTo(x + s * .05, y + s * .74); ctx.lineTo(x - s * .05, y + s * .9); ctx.stroke() } }
    if (p.stars > .3) { ctx.fillStyle = '#ffd84a'; for (const [a, b, c] of [[-1, -.75, 0], [1, -.8, 2], [1, .65, 4]]) star(ctx, W / 2 + a * out, y + b * s, s * .15 * (.75 + .25 * Math.sin(t / 240 + c))) }
    if (p.snore > .5) { ctx.fillStyle = '#8f90a0'; for (const i of [0, 1]) { ctx.font = `600 ${s * (.24 + i * .1)}px ui-rounded,system-ui`; ctx.globalAlpha = .5 + .5 * Math.sin(t / 700 + i); ctx.fillText('z', W / 2 + out + i * s * .24, y - s * (.55 + i * .28)) } ctx.globalAlpha = 1 }
    if (p.dots > .5) for (const i of [0, 1, 2]) { ctx.globalAlpha = .35 + .65 * Math.max(0, Math.sin(t / 260 - i)); disc(ctx, W / 2 + out + i * s * .2, y - s * (.7 + i * .06), s * .06, '#3fdc86') } ctx.globalAlpha = 1
  }
}
function disc(ctx, x, y, r, color) { ctx.fillStyle = color; ctx.beginPath(); ctx.arc(x, y, r, 0, TAU); ctx.fill() }
function heart(ctx, x, y, r) { ctx.beginPath(); ctx.moveTo(x, y + r); ctx.bezierCurveTo(x - r * 1.7, y - r * .1, x - r * .9, y - r * 1.25, x, y - r * .45); ctx.bezierCurveTo(x + r * .9, y - r * 1.25, x + r * 1.7, y - r * .1, x, y + r); ctx.fill() }
function star(ctx, x, y, r) { ctx.beginPath(); for (let i = 0; i < 8; i++) { const a = i * Math.PI / 4, q = i % 2 ? r * .32 : r; ctx.lineTo(x + Math.sin(a) * q, y - Math.cos(a) * q) } ctx.fill() }
function drop(ctx, x, y, r) { ctx.fillStyle = '#9fdcff'; ctx.beginPath(); ctx.moveTo(x, y - r * 1.8); ctx.quadraticCurveTo(x + r * 1.3, y, x, y + r); ctx.quadraticCurveTo(x - r * 1.3, y, x, y - r * 1.8); ctx.fill() }
