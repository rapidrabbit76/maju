package dev.yslee.maju

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.RectF
import android.os.SystemClock
import android.view.View
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.exp
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sin
import kotlin.random.Random
import org.json.JSONObject

class FaceView(context: Context) : View(context) {
    companion object {
        val STYLES = listOf("round", "dot", "line", "cat", "big")
        val MOODS = FACE_MOODS.keys.toList()
        val MOTIONS = FACE_MOTIONS.keys.toList()
        private const val COUNT = Part.COUNT
    }

    private val d = resources.displayMetrics.density
    private val green = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = FaceExtras.GREEN }
    private val small = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.rgb(170, 168, 180)
        textSize = 14 * d
    }
    private val box = RectF()
    private val styles = faceStyles()
    private var made = ""
    private val extras = FaceExtras()
    private val left = Eye(-1)
    private val right = Eye(1)
    private var look = styles.getValue("round")

    var style = "round"
        set(value) {
            val next = if (value in styles) value else "round"
            if (next == field) return
            field = next
            look = styles.getValue(field)
            left.forget()
            right.forget()
            // 눈을 감은 사이에 바뀐 것처럼 보이게 한다.
            blinkAt = SystemClock.uptimeMillis() - 85
            blinkLong = 170f
        }
    /** 콘솔에서 만든 얼굴. */
    fun wear(face: JSONObject) {
        if (face.toString() != made) {
            made = face.toString()
            styles["custom"] = CustomFace(face)
            if (style == "custom") {
                look = styles.getValue("custom")
                left.forget()
                right.forget()
            }
        }
        style = "custom"
    }

    /** 그림으로 만든 얼굴. */
    internal fun wear(pack: PackFace) {
        styles["pack"] = pack
        if (style == "pack") {
            look = pack
            left.forget()
            right.forget()
        }
        style = "pack"
    }

    var subtitleSize = 28f
    var subtitles = true
    var subtitleBackground = Color.argb(204, 0, 0, 0)
    private val captionPaint = Paint()
    /** 자막 글자가 새로 나올 때마다 불린다. */
    var onLetter: (Char, String) -> Unit = { _, _ -> }
    /** 읽기 화면을 끝까지 보여주고 저절로 닫았을 때 불린다. */
    var onPageEnd: () -> Unit = {}
    private var voiced = 0
    var asleep = false
    var online = false
    var note = ""
    /** 이름을 기다리느라 마이크가 켜져 있으면 작은 점으로 알린다. */
    var awaiting = false
    /** 작업 카드가 떠 있으면 얼굴이 비켜난다. 가로는 왼쪽, 세로는 위쪽. */
    var aside = false
    /** 에이전트 화면은 작업 카드보다 넓게 쓴다. */
    var slim = false
    /** 과열. 표정보다 먼저다. */
    var hot = false

    /** 사진으로 견줄 때 저절로 하는 깜빡임과 눈짓을 멈춘다. */
    internal var posing = false

    private var mood = "neutral"
    private var moodUntil = 0L
    private var flash = ""
    private var flashUntil = 0L
    private var lookX = 0f
    private var lookY = 0f
    private var lookAt = 0L
    private var wanderX = 0f
    private var wanderY = 0f
    private var wanderAt = 0L
    private var blinkAt = 0L
    private var blinkLong = 170f
    private var idleAt = 0L
    private var frameAt = 0L

    /** now는 표정, live는 거기에 눈짓을 얹은 값. */
    private val now = FACE_MOODS.getValue("neutral").copyOf()
    private val live = FloatArray(COUNT)
    private var motion = ""
    private var motionAt = 0L
    private var motionLong = 1L
    private var shutLeft = 0f
    private var shutRight = 0f
    private var hopX = 0f
    private var hopY = 0f
    private var gazeX = 0f
    private var gazeY = 0f
    private var busy = true

    private var target = ""
    private var shown = 0f
    private var saying = false
    private var sayUntil = 0L
    private var heard = ""
    private var heardUntil = 0L
    private var hearing = false
    private var level = 0f
    private val words = FaceText()
    private var wordsKey = ""
    private var wordsWide = 0f
    private var wordsRoom = 0f
    private var wordsSize = 0f
    private var scroll = 0f

    private var card: FaceCard? = null
    private var page: FacePage? = null
    private var laid = false
    private var laidBottom = 0f
    private var laidAside = false
    private var laidSlim = false

    private var fresh = true
    private var slide = 0f
    private var zone = 0f
    private var size = 0f
    private var centerX = 0f
    private var centerY = 0f
    private var gap = 1.1f
    private var away = 0f

    init {
        setBackgroundColor(Color.BLACK)
        isForceDarkAllowed = false
        contentDescription = context.getString(R.string.face)
    }

    fun look(x: Float, y: Float) {
        lookX = x.coerceIn(-1f, 1f)
        lookY = y.coerceIn(-1f, 1f)
        lookAt = SystemClock.uptimeMillis()
    }

    private fun pose(name: String) = FACE_MOODS[name] ?: if (name == "flinch") FACE_FLINCH else null

    fun mood(name: String) {
        if (pose(name) == null) return
        mood = name
        moodUntil = SystemClock.uptimeMillis() + when (name) { "thinking" -> 30_000; "wink" -> 3_500; else -> 9_000 }
    }

    /** 반사 반응. 원래 표정 위에 잠깐 덮는다. */
    fun flash(name: String, ms: Long) {
        if (pose(name) == null) return
        flash = name
        flashUntil = SystemClock.uptimeMillis() + ms
    }

    /** 표정은 그대로 두고 눈짓만 한 번 한다. */
    fun play(motion: String) {
        if (motion in FACE_MOTIONS) start(motion, SystemClock.uptimeMillis())
    }

    private fun start(name: String, t: Long) {
        motion = name
        motionAt = t
        motionLong = FACE_MOTIONS[name] ?: 900L
    }

    fun say(piece: String, start: Boolean, end: Boolean) {
        if (start) {
            target = ""
            shown = 0f
            voiced = 0
            scroll = 0f
            saying = true
            heardUntil = 0
        }
        target += piece
        if (end) saying = false
        sayUntil = Long.MAX_VALUE
    }

    fun heard(value: String) {
        heard = value.ifEmpty { context.getString(R.string.missed) }
        heardUntil = SystemClock.uptimeMillis() + 5000
        sayUntil = 0
        scroll = 0f
    }

    fun hearing(on: Boolean, loud: Float) {
        hearing = on
        level = loud
        if (on) sayUntil = 0
    }

    fun card(title: String, value: String, lines: List<String>, seconds: Int) {
        if (page != null) post { onPageEnd() }
        page = null
        card = FaceCard(title, value, lines, SystemClock.uptimeMillis() + seconds * 1000L)
        laid = false
    }

    /** 긴 내용을 화면 가득 보여준다. 넘치면 천천히 올라간다. */
    fun page(title: String, lines: List<String>, seconds: Int) {
        card = null
        page = FacePage(title, lines, seconds, SystemClock.uptimeMillis())
        laid = false
    }

    /** 카드나 읽기 화면이 떠 있었으면 닫고 true. */
    fun dismiss(): Boolean = (card != null || page != null).also {
        card = null
        page = null
    }

    override fun onSizeChanged(w: Int, h: Int, oldw: Int, oldh: Int) {
        val t = SystemClock.uptimeMillis()
        if (oldw == 0 || oldh == 0) {
            fresh = true
        } else {
            slide *= w / oldw.toFloat()
            centerY *= h / oldh.toFloat()
            size *= min(1f, w * 1.5f / oldw)
        }
        zone = 0f
        laid = false
        page?.let { if (t - it.began < 8000) it.began = t }
    }

    private fun ease(from: Float, to: Float, speed: Float, dt: Float): Float {
        val next = from + (to - from) * (1 - exp(-speed * dt))
        if (abs(to - next) < .0015f * max(1f, abs(to))) return to
        busy = true
        return next
    }

    override fun onDraw(canvas: Canvas) {
        if (width == 0 || height == 0) return
        val t = SystemClock.uptimeMillis()
        val dt = if (frameAt == 0L) .016f else min((t - frameAt) / 1000f, .1f)
        frameAt = t
        busy = false
        if (card?.let { t > it.until } == true) card = null
        if (page?.let { t > it.until } == true) {
            page = null
            post { onPageEnd() }
        }
        settle(t, dt)
        stir(t, dt)
        val open = card != null || page != null
        val upright = width < height
        val areaW = width * if (aside && !upright) (if (slim) .4f else .52f) else 1f
        val areaH = height * if (aside && upright) (if (slim) .36f else .55f) else 1f
        val texted = subtitles && words(t, areaW, areaH, open)
        val strip = when {
            !open -> 0f
            texted -> min(words.height, wordsRoom) + 26 * d
            hearing -> 72 * d
            else -> 0f
        }
        face(canvas, t, dt, areaW, areaH, texted, strip, open)
        letters(t, dt, open)
        if (texted) {
            val top = when {
                open -> areaH - strip + 6 * d
                (look as? PackFace)?.whole == true -> areaH - min(words.height, wordsRoom) - 20 * d
                else -> zone + 12 * d
            }
            captionPaint.color = subtitleBackground
            canvas.drawRect(0f, top - 6 * d, areaW, min(areaH, top + min(words.height, wordsRoom) + 20 * d), captionPaint)
            write(canvas, areaW / 2, top, dt)
        }
        if (hearing) {
            val y = if (open || areaH < areaW * 1.3f) areaH - 48 * d else min(areaH - 48 * d, zone + 60 * d)
            for (i in -2..2) {
                val tall = (8 + 44 * level * (1 - abs(i) * .22f) + 5 * sin(t / 130.0 + i)).toFloat() * d
                box.set(areaW / 2 + i * 16 * d - 4 * d, y - tall / 2, areaW / 2 + i * 16 * d + 4 * d, y + tall / 2)
                canvas.drawRoundRect(box, 4 * d, 4 * d, green)
            }
        }
        if (awaiting && online) canvas.drawCircle(22 * d, 25 * d, 4 * d, green)
        if (note.isNotEmpty() || !online) canvas.drawText(if (online) note else context.getString(R.string.waiting), 40 * d, 30 * d, small)
        if (asleep && !hot) postInvalidateDelayed(66) else if (busy) postInvalidateOnAnimation() else postInvalidateDelayed(16)
    }

    /** 지금 지을 표정으로 다가간다. */
    private fun settle(t: Long, dt: Float) {
        val quick = t < flashUntil
        val goal = when {
            quick -> pose(flash)!!
            hot -> FACE_MOODS.getValue("hot")
            asleep -> FACE_ASLEEP
            t < moodUntil -> pose(mood)!!
            else -> FACE_MOODS.getValue("neutral")
        }
        (look as? PackFace)?.mood = when {
            quick -> flash
            hot -> "hot"
            asleep -> "asleep"
            t < moodUntil -> mood
            else -> "neutral"
        }
        val k = 1 - exp((if (quick) -28f else -11f) * dt)
        for (i in 0 until COUNT) {
            var to = goal[i]
            if (hot && (i == Part.HEAT || i == Part.SWEAT || i == Part.STEAM)) to = 1f
            val gone = to - now[i]
            if (abs(gone) < .003f) {
                now[i] = to
            } else {
                now[i] += gone * k
                busy = true
            }
        }
        System.arraycopy(now, 0, live, 0, COUNT)

        val still = posing || asleep || hearing || hot || sayUntil > t
        val seen = t - lookAt < 700
        if (t > wanderAt) {
            wanderX = (Random.nextFloat() * 1.2f - .6f) * .35f
            wanderY = (Random.nextFloat() - .5f) * .25f
            wanderAt = t + Random.nextLong(1800, 4200)
        }
        if (still || idleAt == 0L) idleAt = max(idleAt, t + Random.nextLong(8000, 20_000))
        else if (t > idleAt) {
            idleAt = t + Random.nextLong(8000, 20_000)
            if (motion.isEmpty() && t > flashUntil && t > moodUntil) start(when (Random.nextInt(if (seen) 6 else 10)) {
                0, 1 -> "double_blink"
                2 -> "slow_blink"
                3 -> "squint"
                4 -> "perk"
                5 -> if (Random.nextInt(3) == 0) "wink" else "double_blink"
                6 -> "look_around"
                else -> "glance"
            }, t)
        }
        val free = asleep || seen
        val wantX = if (asleep) 0f else if (seen) lookX else (wanderX + goal[Part.GX])
        val wantY = if (asleep) goal[Part.GY] else if (seen) lookY + goal[Part.GY] * .35f else wanderY * (1 - abs(goal[Part.GY])) + goal[Part.GY]
        gazeX = ease(gazeX, wantX.coerceIn(-1f, 1f), if (free) 20f else 7f, dt)
        gazeY = ease(gazeY, wantY.coerceIn(-1f, 1f), if (free) 20f else 7f, dt)
    }

    private fun hump(k: Float, a: Float, b: Float) = if (k <= a || k >= b) 0f else sin((k - a) / (b - a) * PI).toFloat()

    private fun hold(k: Float, a: Float, b: Float, edge: Float): Float {
        val v = min((k - a) / edge, (b - k) / edge).coerceIn(0f, 1f)
        return v * v * (3 - 2 * v)
    }

    private fun stir(t: Long, dt: Float) {
        if (t > blinkAt + blinkLong) {
            blinkAt = t + Random.nextLong(2200, 5600)
            blinkLong = if (Random.nextInt(6) == 0) 260f else 170f
        }
        val blink = if (t < blinkAt || asleep || posing) 0f else hump((t - blinkAt) / blinkLong, 0f, 1f)
        shutLeft = blink
        shutRight = blink
        if (blink > 0) busy = true
        hopX = 0f
        hopY = 0f
        live[Part.GX] = gazeX
        live[Part.GY] = gazeY
        if (motion.isEmpty()) return
        val k = (t - motionAt) / motionLong.toFloat()
        if (k >= 1f) {
            motion = ""
            return
        }
        busy = true
        val whole = hold(k, 0f, 1f, .16f)
        when (motion) {
            "blink" -> shut(hump(k, 0f, 1f))
            "double_blink" -> shut(max(hump(k, 0f, .42f), hump(k, .5f, 1f)))
            "slow_blink" -> shut(hold(k, 0f, 1f, .4f))
            "wink" -> {
                live[Part.ARCH_R] = max(live[Part.ARCH_R], whole)
                live[Part.ROLL] += 5 * whole
                live[Part.SMILE] = max(live[Part.SMILE], .24f * whole)
            }
            "roll" -> {
                val a = k * 2 * PI
                aim((sin(a) * .95).toFloat(), (-cos(a) * .95).toFloat(), whole)
            }
            "look_around" -> aim(-.9f * hold(k, .03f, .36f, .09f) + .9f * hold(k, .4f, .74f, .09f),
                -.5f * hold(k, .4f, .74f, .09f), hold(k, 0f, .95f, .08f))
            "glance" -> aim(if (motionAt % 2 == 0L) .75f else -.75f, .1f, hold(k, 0f, 1f, .2f))
            "squint" -> {
                live[Part.H] *= 1 - .4f * whole
                live[Part.LID] += .05f * whole
                live[Part.LOW] += .05f * whole
                live[Part.W] *= 1 + .06f * whole
            }
            "widen", "perk" -> {
                val much = if (motion == "widen") 1f else .4f
                live[Part.W] *= 1 + .1f * whole * much
                live[Part.H] *= 1 + .18f * whole * much
                live[Part.LID] *= 1 - whole * much
                live[Part.PUPIL] *= 1 - .25f * whole * much
            }
            "bounce" -> {
                val jump = abs(sin(k * PI * 3)).toFloat() * (1 - k)
                hopY = -.34f * jump
                live[Part.H] *= 1 + .1f * jump - .12f * (1 - k) * hump(k * 3 % 1f, .8f, 1.2f)
                live[Part.W] *= 1 - .05f * jump
            }
            "shake" -> hopX = sin(k * PI * 8).toFloat() * .16f * (1 - k)
            "sparkle" -> {
                live[Part.STARS] = max(live[Part.STARS], whole)
                live[Part.H] *= 1 + .06f * whole
                live[Part.PUPIL] *= 1 + .14f * whole
                live[Part.SLIT] = max(live[Part.SLIT], .8f * whole)
            }
            "hearts" -> {
                live[Part.HEARTS] = max(live[Part.HEARTS], whole)
                live[Part.PINK] = max(live[Part.PINK], whole)
                live[Part.SMILE] = max(live[Part.SMILE], .3f * whole)
            }
            "tears" -> {
                live[Part.TEARS] = max(live[Part.TEARS], whole)
                live[Part.SLANT] = min(live[Part.SLANT], live[Part.SLANT] * (1 - whole) - .26f * whole)
                live[Part.GY] += .2f * whole
            }
        }
    }

    private fun shut(k: Float) {
        shutLeft = max(shutLeft, k)
        shutRight = max(shutRight, k)
    }

    private fun aim(x: Float, y: Float, k: Float) {
        live[Part.GX] += (x - live[Part.GX]) * k
        live[Part.GY] += (y - live[Part.GY]) * k
    }

    private fun face(canvas: Canvas, t: Long, dt: Float, areaW: Float, areaH: Float, texted: Boolean, strip: Float, open: Boolean) {
        val upright = areaW < areaH * 1.3f
        val tall = areaH > areaW * 1.3f
        val top = if (width < height) 40 * d else 12 * d
        val text = min(words.height, wordsRoom) + 12 * d
        // 세로에서는 글이 화면 끝이 아니라 얼굴 바로 아래에 붙는다.
        val floor = when {
            texted && !open -> if (tall) min(areaH * .5f, areaH - text - 26 * d) else areaH - text - 20 * d
            hearing && !open && !tall -> areaH * .82f
            tall -> areaH * .7f
            else -> areaH * .92f
        }
        slide = if (fresh) areaW else ease(slide, areaW, 9f, dt)
        zone = if (fresh || zone == 0f) floor else ease(zone, floor, 13f, dt)

        val style = look
        val wantGap = max(if (upright) 1.02f else 1.12f, style.wide * if (upright) .78f else .92f).let { usual -> style.space?.let { it * if (upright) .9f else 1f } ?: usual }
        val sway = if (upright) .28f else .42f
        val high = max(style.tall * max(1f, live[Part.H]), if (style is DotFace) 1.84f else 0f) + style.room
        val body = if (upright) areaW * .5f / (wantGap + style.wide * .5f + .32f) else min(areaW, areaH * 2.17f) * .17f
        val fits = max(10f, (zone - top - 14 * d) / (high + style.crown + .3f))
        size = min(if (fresh) body else ease(size, min(body, fits), 11f, dt), max(fits, 1f))
        gap = if (fresh) wantGap else ease(gap, wantGap, 11f, dt)
        val u = size
        val pant = live[Part.PANT]
        val breath = if (pant > .1f) sin(t / 1000.0 * PI * 2 * 1.7).toFloat() * .025f * pant
            else sin(t / (if (asleep) 1400.0 else 2300.0) * PI).toFloat() * .015f
        val goalY = top + (zone - top - 10 * d + style.crown * u) / 2
        centerX = slide / 2
        centerY = if (fresh) goalY else ease(centerY, goalY, 13f, dt)
        away = if (fresh) (if (open) 1f else 0f) else ease(away, if (open) 1f else 0f, 9f, dt)
        fresh = false

        val mini = (if (width < height) 25 else 23) * d
        var toX = 0f
        var toY = 0f
        if (open) {
            lay(areaW, areaH, strip, mini)
            card?.let {
                toX = it.eyeX
                toY = it.eyeY
                it.draw(canvas, away, d)
            }
            page?.let {
                toX = 30 * d + mini * 1.62f
                toY = if (width < height) 74 * d else 62 * d
                it.shrink(areaH - max(strip, 18 * d))
                if (it.draw(canvas, t, away)) busy = true
            }
            miniX = toX
            miniY = toY
        }
        val scale = 1 + (mini / u - 1) * away
        val pack = style as? PackFace
        pack?.behind(canvas, width.toFloat(), height.toFloat(), 1 - away)
        if (pack?.whole == true) {
            val k = 1 - away
            val half = mini * 1.62f
            whole.set((miniX - half) * away, (miniY - half * .62f) * away, areaW * k + (miniX + half) * away, areaH * k + (miniY + half * .62f) * away)
            if (pack.draw(canvas, whole, t, max(shutLeft, shutRight) > .5f, sayUntil > t && shown < target.length && t / 160 % 2 == 0L, gazeX, gazeY)) busy = true
            return
        }
        var x = centerX + (miniX - centerX) * away
        var y = centerY + (miniY - centerY) * away
        val led = style as? DotFace
        if (led != null) {
            led.prepare(u, min(width.toFloat(), height * 2.17f) * if (width < height) .3f else .17f)
            // 판은 움직이지 않는다. 얼굴이 옮겨 가면 켜지는 칸이 바뀐다.
            if (away == 0f) {
                x = Math.round(x / led.cell) * led.cell.toFloat()
                y = Math.round(y / led.cell) * led.cell.toFloat()
            }
            whole.set(-x / scale, -y / scale, (width - x) / scale, (height - y) / scale)
        }
        canvas.save()
        canvas.translate(x, y)
        canvas.scale(scale, scale)
        eyes(canvas, style, t, u, sway * style.sway, breath)
        canvas.restore()
    }

    private val whole = RectF()
    private var miniX = 0f
    private var miniY = 0f

    private fun lay(areaW: Float, areaH: Float, strip: Float, mini: Float) {
        val bottom = areaH - strip
        val same = if (page != null) true else abs(bottom - laidBottom) < 1
        if (laid && same && laidAside == aside && laidSlim == slim) return
        laid = true
        laidBottom = bottom
        laidAside = aside
        laidSlim = slim
        val upright = width < height
        card?.lay(0f, 0f, areaW, bottom, areaW < bottom * 1.3f, mini, d)
        page?.lay(30 * d, if (upright) 106 * d else 45 * d, areaW - 26 * d, areaH - 18 * d,
            if (upright) 30 * d else 30 * d + mini * 3.24f + 18 * d, 24 * d, d)
    }

    /** 원점이 얼굴 가운데인 자리에서 두 눈과 덧그림을 그린다. */
    private fun eyes(canvas: Canvas, style: FaceStyle, t: Long, u: Float, sway: Float, breath: Float) {
        val gx = live[Part.GX]
        val gy = live[Part.GY]
        val high = u * style.tall
        val dx = (gx * sway + hopX) * u
        val dy = (gy * sway * .52f + hopY + breath) * u
        style.color(live[Part.PINK], live[Part.HEAT])
        val near = 1 - away
        val led = style as? DotFace
        canvas.save()
        if (led != null) {
            led.panel = near
            led.board(canvas, whole)
        } else {
            canvas.rotate(live[Part.ROLL])
        }
        for (i in 0..1) {
            val e = if (i == 0) left else right
            val shut = if (i == 0) shutLeft else shutRight
            val grow = 1 + e.side * gx * sway * .1f
            val odd = if (i == 1) 1 + live[Part.ODD] else 1f
            e.w = u * style.wide * live[Part.W] * grow
            e.open = high * live[Part.H] * grow * odd
            e.h = e.open * (1 - .94f * shut)
            e.slant = live[Part.SLANT]
            e.smile = live[Part.SMILE]
            e.lid = live[Part.LID] - if (i == 1) min(live[Part.ODD], live[Part.LID]).coerceAtLeast(0f) * .6f else 0f
            e.low = live[Part.LOW]
            e.gx = gx
            e.gy = gy
            e.pupil = live[Part.PUPIL]
            e.slit = live[Part.SLIT]
            e.heart = live[Part.HEART_EYE]
            e.arch = if (i == 0) live[Part.ARCH_L] else live[Part.ARCH_R]
            e.squeeze = live[Part.SQUEEZE]
            e.spiral = live[Part.SPIRAL]
            if (led != null) {
                val cell = led.cell.toFloat()
                val tip = -live[Part.ROLL] * .02f * e.side * -1
                led.eye(canvas, e, Math.round((e.side * gap * u + dx) / cell), Math.round((dy + tip * u) / cell), t)
            } else {
                canvas.save()
                canvas.translate(e.side * gap * u + dx, dy)
                style.eye(canvas, e, t)
                canvas.restore()
            }
        }
        val half = high * live[Part.H] / 2
        val pant = live[Part.PANT]
        if (pant > .3f) extras.pant(canvas, style, dx * .7f, min(dy + high * .24f, zone - centerY - u * .46f), u, t, pant)
        else if (sayUntil > t && shown < target.length) {
            style.mouth(canvas, dx * .8f, dy + high * .44f, u, abs(sin(t / 95.0)).toFloat())
        } else if (near > .5f) style.idle(canvas, dx * .8f, dy, half, gap * u, u)
        canvas.restore()
        if (near > .7f) {
            extras.floor = zone - centerY
            extras.draw(canvas, style, live, t, u, gap * u, half, (gap + style.wide * .5f) * u, dx, dy)
        }
    }

    /** 자막 줄을 준비한다. 글자가 드러나는 것은 letters가 맡아서 줄 나누기는 글이 바뀔 때만 한다. */
    private fun words(t: Long, areaW: Float, areaH: Float, open: Boolean): Boolean {
        val mine = sayUntil > t && target.isNotBlank()
        if (!mine && (heardUntil <= t || hearing)) return false
        val value = if (mine) target else heard
        val upright = width < height
        val wide = areaW - (if (upright) 44 else 60) * d
        val room = areaH * if (open) .2f else if (areaH > areaW * 1.3f) .42f else .34f
        val most = subtitleSize * d * (if (mine) 1f else .72f) * if (open) .78f else 1f
        if (value !== wordsKey || wide != wordsWide || room != wordsRoom || most != wordsSize) {
            wordsKey = value
            wordsWide = wide
            wordsRoom = room
            wordsSize = most
            words.fit(value, wide, room, most, min(most, (if (upright) 20 else 18) * d), true)
        }
        val bright = Color.alpha(subtitleBackground) >= 160 && Color.luminance(subtitleBackground) > .4f
        words.paint.color = if (bright) Color.BLACK else if (mine) Color.WHITE else Color.rgb(215, 215, 224)
        words.paint.setShadowLayer(2 * d, 0f, d, if (bright) Color.WHITE else Color.BLACK)
        return true
    }

    private fun letters(t: Long, dt: Float, open: Boolean) {
        if (sayUntil <= t) return
        busy = true
        // 눈이 비켜난 다음에 글자가 나와야 겹치지 않는다.
        if (subtitles && !open && (look as? PackFace)?.whole != true && zone - centerY < size * .4f) return
        shown = min(shown + dt * 17, target.length.toFloat())
        for (i in voiced until shown.toInt()) {
            val c = target[i]
            if (c in ".,!?~" || !c.isWhitespace() && i % 2 == 0) onLetter(c, mood)
        }
        voiced = shown.toInt()
        if (!saying && shown >= target.length && sayUntil == Long.MAX_VALUE) sayUntil = t + 2500 + target.length * 70L
    }

    /** 가장 작은 글씨로도 넘치면 지금 나오는 줄이 보이게 올린다. */
    private fun write(canvas: Canvas, x: Float, top: Float, dt: Float) {
        val mine = wordsKey === target
        val until = if (mine) shown.toInt() else Int.MAX_VALUE
        if (words.height <= wordsRoom + 1) return words.draw(canvas, x, top, .5f, until)
        val rows = (wordsRoom / words.line).toInt()
        val last = if (mine) words.lineOf(until) else 0
        scroll = ease(scroll, max(0, last + 1 - rows) * words.line, 8f, dt)
        canvas.save()
        canvas.clipRect(0f, top, x * 2, top + rows * words.line)
        words.draw(canvas, x, top - scroll, .5f, until)
        canvas.restore()
    }
}
