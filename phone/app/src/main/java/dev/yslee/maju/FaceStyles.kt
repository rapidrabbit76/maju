package dev.yslee.maju

import android.graphics.Bitmap
import android.graphics.BitmapShader
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Path
import android.graphics.RectF
import android.graphics.Shader
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.ceil
import kotlin.math.cos
import kotlin.math.floor
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt
import kotlin.math.sin

internal val PINK = Color.rgb(255, 122, 160)
internal val HEAT = Color.rgb(255, 88, 40)
internal val WATER = Color.rgb(120, 196, 255)

internal fun mix(a: Int, b: Int, k: Float): Int {
    if (k <= 0f) return a
    if (k >= 1f) return b
    return Color.rgb((Color.red(a) + (Color.red(b) - Color.red(a)) * k).toInt(),
        (Color.green(a) + (Color.green(b) - Color.green(a)) * k).toInt(),
        (Color.blue(a) + (Color.blue(b) - Color.blue(a)) * k).toInt())
}

/** 지금 그릴 눈 하나. 가운데가 (0, 0)이고 모양이 바뀔 때만 경로를 다시 만든다. */
internal class Eye(val side: Int) {
    var w = 0f
    var h = 0f
    /** 깜빡임을 빼고 본 높이. */
    var open = 0f
    var slant = 0f
    var smile = 0f
    var lid = 0f
    var low = 0f
    var gx = 0f
    var gy = 0f
    var pupil = 1f
    var slit = 0f
    var heart = 0f
    var arch = 0f
    var squeeze = 0f
    var spiral = 0f
    val a = Path()
    val b = Path()
    val c = Path()
    private val key = FloatArray(12)

    fun changed(): Boolean {
        var any = false
        for (i in key.indices) {
            val v = when (i) {
                0 -> w; 1 -> h; 2 -> slant; 3 -> smile; 4 -> lid; 5 -> low
                6 -> gx; 7 -> gy; 8 -> pupil; 9 -> slit; 10 -> heart; else -> open
            }
            if (abs(v - key[i]) > if (i < 2 || i == 11) .4f else .003f) any = true
        }
        if (any) {
            key[0] = w; key[1] = h; key[2] = slant; key[3] = smile; key[4] = lid; key[5] = low
            key[6] = gx; key[7] = gy; key[8] = pupil; key[9] = slit; key[10] = heart; key[11] = open
        }
        return any
    }

    /** 거의 감았을 때 눈동자 구멍이 남으면 눈이 둘로 갈라져 보인다. */
    val closing get() = h < open * .3f

    fun forget() = key.fill(-9f)
}

/** 얼굴 종류 하나. 크기는 눈 너비 기준값 u에 대한 비율이다. */
internal abstract class FaceStyle(val tint: Int, val wide: Float = 1f, val tall: Float = 1.35f, val sway: Float = 1f, val crown: Float = 0f) {
    /** 두 눈 사이. 비우면 눈 너비에 맞춘다. */
    open val space: Float? = null
    /** 입 자리까지 넣은 높이. */
    open val room = 0f

    /** 말하지 않을 때의 입과 볼. half는 눈 높이의 반이다. */
    open fun idle(canvas: Canvas, x: Float, y: Float, half: Float, gap: Float, u: Float) = Unit

    protected val fill = Paint(Paint.ANTI_ALIAS_FLAG)
    protected val line = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeCap = Paint.Cap.ROUND
        strokeJoin = Paint.Join.ROUND
    }
    protected val box = RectF()
    protected val cut = Path()
    protected var main = tint
    protected var pink = 0f
    protected var heat = 0f
    protected open val bold = .15f
    protected open val heartPupil = false
    protected open val curl: Path = SPIRAL

    fun color(pink: Float, heat: Float): Int {
        this.pink = pink
        this.heat = heat
        main = mix(mix(tint, PINK, pink), HEAT, heat)
        return main
    }

    /** 감은 눈, 하트, 소용돌이로 바뀔 때는 원래 눈이 접힌 다음 새 모양이 펴진다. */
    open fun eye(canvas: Canvas, e: Eye, t: Long) {
        val heart = if (heartPupil) 0f else e.heart
        val other = max(max(heart, e.spiral), max(e.squeeze, abs(e.arch)))
        if (other < .5f) {
            e.h *= 1 - other * 1.7f
            open(canvas, e, t)
            return
        }
        val k = (other - .5f) * 2
        line.color = main
        line.strokeWidth = e.w * bold * (.4f + .6f * k)
        when (other) {
            heart -> heart(canvas, e, k * (1 + .05f * sin(t / 150.0).toFloat()))
            e.spiral -> {
                canvas.save()
                canvas.rotate((t % 1800) / 5f * e.side)
                val s = e.w * k
                canvas.scale(s, s)
                line.strokeWidth = bold * .68f
                canvas.drawPath(curl, line)
                canvas.restore()
            }
            e.squeeze -> squeeze(canvas, e, k)
            else -> arch(canvas, e, k)
        }
    }

    protected abstract fun open(canvas: Canvas, e: Eye, t: Long)

    protected open fun heart(canvas: Canvas, e: Eye, k: Float) {
        fill.color = main
        canvas.save()
        canvas.scale(e.w * .56f * k, e.w * .56f * k)
        canvas.drawPath(HEART, fill)
        canvas.restore()
    }

    protected open fun arch(canvas: Canvas, e: Eye, k: Float) {
        val r = e.w * .44f
        val bend = e.w * .4f * k
        if (e.arch > 0) box.set(-r, -bend * .7f, r, bend * 1.3f) else box.set(-r, -bend * 1.3f, r, bend * .7f)
        canvas.drawArc(box, if (e.arch > 0) 196f else 16f, 148f, false, line)
    }

    protected open fun squeeze(canvas: Canvas, e: Eye, k: Float) {
        val x = e.w * .34f * e.side
        val y = e.w * .3f * k
        cut.rewind()
        cut.moveTo(x, -y)
        cut.lineTo(-x, 0f)
        cut.lineTo(x, y)
        canvas.drawPath(cut, line)
    }

    open fun mouth(canvas: Canvas, x: Float, y: Float, u: Float, open: Float) {
        val tall = u * (.035f + .1f * open)
        box.set(x - u * .13f, y - tall / 2, x + u * .13f, y + tall / 2)
        fill.color = main
        canvas.drawRoundRect(box, tall / 2, tall / 2, fill)
    }

    protected fun heartAt(p: Path, x: Float, y: Float, r: Float) {
        p.moveTo(x, y + r * .9f)
        p.cubicTo(x - r * .5f, y + r * .5f, x - r, y + r * .1f, x - r, y - r * .34f)
        p.cubicTo(x - r, y - r, x - r * .12f, y - r, x, y - r * .46f)
        p.cubicTo(x + r * .12f, y - r, x + r, y - r, x + r, y - r * .34f)
        p.cubicTo(x + r, y + r * .1f, x + r * .5f, y + r * .5f, x, y + r * .9f)
        p.close()
    }

    /** 검은 도형으로 덮으면 MIUI가 색을 뒤집으므로 눈꺼풀은 경로를 잘라 만든다. */
    protected fun lids(p: Path, e: Eye) {
        val x = e.w / 2 + 4
        val top = -e.h / 2
        if (abs(e.slant) > .01f || e.lid > .01f) {
            cut.rewind()
            cut.moveTo(-x * e.side, top - 4)
            cut.lineTo(x * e.side, top - 4)
            cut.lineTo(x * e.side, top + e.h * (e.lid + max(0f, -e.slant)))
            cut.lineTo(-x * e.side, top + e.h * (e.lid + max(0f, e.slant)))
            cut.close()
            p.op(cut, Path.Op.DIFFERENCE)
        }
        if (e.low > .01f) {
            cut.rewind()
            cut.addRect(-x, e.h * (.5f - e.low), x, e.h, Path.Direction.CW)
            p.op(cut, Path.Op.DIFFERENCE)
        }
        if (e.smile > .01f) {
            cut.rewind()
            cut.addOval(-e.w * .72f, e.h * (.5f - e.smile), e.w * .72f, e.h * 1.5f, Path.Direction.CW)
            p.op(cut, Path.Op.DIFFERENCE)
        }
    }

    companion object {
        val HEART = Path().apply {
            moveTo(0f, .86f)
            cubicTo(-.42f, .5f, -1f, .12f, -1f, -.34f)
            cubicTo(-1f, -.72f, -.72f, -.9f, -.48f, -.9f)
            cubicTo(-.24f, -.9f, -.08f, -.76f, 0f, -.56f)
            cubicTo(.08f, -.76f, .24f, -.9f, .48f, -.9f)
            cubicTo(.72f, -.9f, 1f, -.72f, 1f, -.34f)
            cubicTo(1f, .12f, .42f, .5f, 0f, .86f)
            close()
        }
        val SPIRAL = spiral(28)
        fun spiral(steps: Int) = Path().apply {
            val n = (steps * 2.6f).toInt()
            for (i in 0..n) {
                val a = 2 * PI * i / steps
                val r = .03f + .43f * i / n
                val x = (cos(a) * r).toFloat()
                val y = (sin(a) * r).toFloat()
                if (i == 0) moveTo(x, y) else lineTo(x, y)
            }
        }
    }
}

private class RoundFace : FaceStyle(Color.rgb(242, 238, 255)) {
    override fun open(canvas: Canvas, e: Eye, t: Long) {
        if (e.changed()) {
            box.set(-e.w / 2, -e.h / 2, e.w / 2, e.h / 2)
            val r = min(e.w, e.h) * .36f
            e.a.rewind()
            e.a.addRoundRect(box, r, r, Path.Direction.CW)
            lids(e.a, e)
        }
        fill.color = main
        canvas.drawPath(e.a, fill)
    }
}

/** 가는 선으로만 그린 눈. 눈썹이 표정을 거든다. */
private class LineFace : FaceStyle(Color.rgb(236, 234, 248), 1.02f, 1.24f, .8f, .24f) {
    override val bold = .062f

    override fun open(canvas: Canvas, e: Eye, t: Long) {
        if (e.changed()) {
            e.a.rewind()
            e.a.addOval(-e.w / 2, -e.h / 2, e.w / 2, e.h / 2, Path.Direction.CW)
            lids(e.a, e)
            val r = e.w * .15f * e.pupil
            val x = e.gx * e.w * .2f
            val y = (e.lid - e.low - e.smile * .75f) * e.h * .5f + e.gy * e.h * .17f
            e.b.rewind()
            e.b.addCircle(x, y, r, Path.Direction.CW)
            e.b.op(e.a, Path.Op.INTERSECT)
        }
        line.color = main
        line.strokeWidth = e.w * bold
        canvas.drawPath(e.a, line)
        fill.color = main
        canvas.drawPath(e.b, fill)
        brow(canvas, e)
    }

    private fun brow(canvas: Canvas, e: Eye) {
        val x = e.w * .3f * e.side
        val y = -e.open * (.5f - e.lid * .7f) - e.w * .17f
        val a = y + e.slant * e.w * .55f
        val b = y - e.slant * e.w * .4f
        cut.rewind()
        cut.moveTo(-x, a)
        cut.quadTo(0f, (a + b) / 2 - e.w * .08f * (1 - abs(e.slant) * 2), x, b)
        canvas.drawPath(cut, line)
    }

    override fun arch(canvas: Canvas, e: Eye, k: Float) {
        super.arch(canvas, e, k)
        if (e.arch > 0) brow(canvas, e)
    }

    override fun heart(canvas: Canvas, e: Eye, k: Float) {
        canvas.save()
        val s = e.w * .5f * k
        canvas.scale(s, s)
        line.strokeWidth = bold * 2
        canvas.drawPath(HEART, line)
        canvas.restore()
    }

    override fun mouth(canvas: Canvas, x: Float, y: Float, u: Float, open: Float) {
        line.color = main
        line.strokeWidth = u * bold
        val tall = u * .1f * open
        box.set(x - u * .09f, y - tall / 2, x + u * .09f, y + tall / 2)
        canvas.drawOval(box, line)
    }
}

private class CatFace : FaceStyle(Color.rgb(255, 212, 84), 1.3f, 1.26f, .7f) {
    override val bold = .12f
    override val heartPupil = true

    override fun open(canvas: Canvas, e: Eye, t: Long) {
        if (e.changed()) {
            val w = e.w * e.side
            e.a.rewind()
            e.a.moveTo(-.5f * w, .16f * e.h)
            e.a.cubicTo(-.36f * w, -.46f * e.h, .16f * w, -.74f * e.h, .5f * w, -.2f * e.h)
            e.a.cubicTo(.46f * w, .42f * e.h, -.14f * w, .74f * e.h, -.5f * w, .16f * e.h)
            e.a.close()
            lids(e.a, e)
            val x = e.gx * e.w * .17f
            val y = e.gy * e.h * .12f + (e.lid - e.low) * e.h * .3f - e.smile * e.h * .42f
            cut.rewind()
            if (e.closing) {
                cut.addRect(0f, 0f, 0f, 0f, Path.Direction.CW)
            } else if (e.heart > .5f) {
                heartAt(cut, x, y, e.w * .25f * e.heart)
            } else {
                val ry = e.open * (.39f - .4f * e.smile - .35f * max(0f, -e.slant) - .3f * e.low - .3f * e.lid) * (.7f + .3f * e.pupil)
                val rx = min(ry, e.w * (.055f + .2f * e.slit) * (.6f + .4f * e.pupil))
                cut.moveTo(x, y - ry)
                cut.cubicTo(x + rx * 1.33f, y - ry * .5f, x + rx * 1.33f, y + ry * .5f, x, y + ry)
                cut.cubicTo(x - rx * 1.33f, y + ry * .5f, x - rx * 1.33f, y - ry * .5f, x, y - ry)
                cut.close()
            }
            e.b.rewind()
            if (!e.closing) e.b.addCircle(x - e.w * (.09f + .06f * e.slit), y - e.open * (.17f - .16f * e.lid), e.w * .055f, Path.Direction.CW)
            e.b.op(e.a, Path.Op.INTERSECT)
            e.a.op(cut, Path.Op.DIFFERENCE)
        }
        fill.color = main
        canvas.drawPath(e.a, fill)
        fill.color = Color.WHITE
        canvas.drawPath(e.b, fill)
    }

    override fun mouth(canvas: Canvas, x: Float, y: Float, u: Float, open: Float) {
        line.color = main
        line.strokeWidth = u * .045f
        val r = u * .11f
        val deep = u * (.07f + .1f * open)
        box.set(x - r * 2, y - deep, x, y + deep * .6f)
        canvas.drawArc(box, 10f, 160f, false, line)
        box.offset(r * 2, 0f)
        canvas.drawArc(box, 10f, 160f, false, line)
    }
}

/** 흰자와 큰 눈동자, 반짝이는 빛 두 점. */
private class BigFace : FaceStyle(Color.rgb(250, 248, 255), 1.3f, 1.44f, .55f) {
    private val iris = Color.rgb(98, 64, 206)
    private val glow = Color.rgb(160, 126, 255)
    override val bold = .1f
    private val shape = Path()

    /** 눈을 반쯤 감아도 눈동자가 눈을 둘로 가르지 않게 줄인다. */
    private fun iris(e: Eye) = min(e.w * .4f * (.4f + .6f * e.pupil), e.open * (1 - e.lid - e.low - e.smile * .75f) * .57f)

    override val heartPupil = true

    override fun open(canvas: Canvas, e: Eye, t: Long) {
        if (e.changed()) {
            shape.rewind()
            shape.addOval(-e.w / 2, -e.h / 2, e.w / 2, e.h / 2, Path.Direction.CW)
            lids(shape, e)
            val r = iris(e)
            val x = e.gx * e.w * .11f - e.side * e.w * .03f
            val y = e.gy * e.open * .11f + (e.lid * .42f - e.low * .45f - e.smile * .36f) * e.h
            e.b.rewind()
            if (!e.closing) e.b.addCircle(x, y, r, Path.Direction.CW)
            e.a.set(shape)
            e.a.op(e.b, Path.Op.DIFFERENCE)
            e.b.op(shape, Path.Op.INTERSECT)
            cut.rewind()
            if (e.heart > .5f) {
                heartAt(cut, x, y, r * .72f * e.heart)
            } else {
                cut.addCircle(x, y - r * .04f, r * .58f, Path.Direction.CW)
            }
            e.b.op(cut, Path.Op.DIFFERENCE)
            e.c.rewind()
            e.c.addOval(x - r * .74f, y + r * .1f, x + r * .74f, y + r * .92f, Path.Direction.CW)
            e.c.op(e.b, Path.Op.INTERSECT)
        }
        val x = e.gx * e.w * .11f - e.side * e.w * .03f
        val y = e.gy * e.open * .11f + (e.lid * .42f - e.low * .45f - e.smile * .36f) * e.h
        val r = iris(e)
        fill.color = mix(mix(tint, PINK, pink * .16f), Color.rgb(255, 176, 140), heat)
        canvas.drawPath(e.a, fill)
        fill.color = mix(mix(iris, Color.rgb(226, 58, 112), pink), Color.rgb(196, 34, 16), heat)
        canvas.drawPath(e.b, fill)
        fill.color = mix(mix(glow, Color.rgb(255, 140, 176), pink), Color.rgb(255, 110, 50), heat)
        canvas.drawPath(e.c, fill)
        if (e.h * (1 - e.lid - e.low) > r * 1.5f) {
            fill.color = Color.WHITE
            canvas.drawCircle(x - r * .36f, y - r * .38f, r * .27f, fill)
            canvas.drawCircle(x + r * .4f, y + r * .3f, r * .12f, fill)
        }
    }
}

/** LED 판. 점 하나짜리 무늬를 이어 붙여 그려서 점이 많아도 가볍다. */
internal class DotFace : FaceStyle(Color.rgb(92, 226, 255)) {
    private val dots = Paint().apply { isFilterBitmap = true }
    private var made = 0
    var cell = 1
        private set
    var panel = 1f

    /** 점 크기는 화면에 맞춰 정하고, 자막 때문에 눈이 많이 작아질 때만 줄인다. 판이 늘었다 줄었다 하면 LED 같지 않다. */
    fun prepare(u: Float, usual: Float) {
        val size = max(4, (min(usual, u * 1.55f) / 8).roundToInt())
        cell = made
        if (abs(size - made) <= made * .12f) return
        cell = size
        val tile = Bitmap.createBitmap(size, size, Bitmap.Config.ALPHA_8)
        Canvas(tile).drawCircle(size / 2f, size / 2f, size * .41f, Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.WHITE })
        dots.shader = BitmapShader(tile, Shader.TileMode.REPEAT, Shader.TileMode.REPEAT)
        made = size
    }

    /** 꺼진 LED까지 화면 끝에서 끝까지 보여서 폰 전체가 판처럼 느껴지게 한다. view는 원점에서 잰 화면의 네 변이다. */
    fun board(canvas: Canvas, view: RectF) {
        if (panel <= .01f) return
        dots.color = Color.rgb(40, 40, 54)
        dots.alpha = (255 * panel).toInt()
        canvas.drawRect(floor(view.left / cell) * cell, floor(view.top / cell) * cell, ceil(view.right / cell) * cell, ceil(view.bottom / cell) * cell, dots)
        dots.alpha = 255
    }

    override fun open(canvas: Canvas, e: Eye, t: Long) = Unit

    /** 눈의 가운데를 칸 번호로 받는다. */
    fun eye(canvas: Canvas, e: Eye, col: Int, row: Int, t: Long) {
        dots.color = main
        val other = max(max(e.heart, e.spiral), max(e.squeeze, abs(e.arch)))
        if (other > .5f) {
            when (other) {
                e.heart -> stamp(canvas, if (t % 700 < 350) BIG_HEART else BIG_HEART_IN, col - 5, row - 4, false)
                e.spiral -> spiral(canvas, col - 4, row - 4, (t / 220 % 4).toInt(), e.side)
                e.squeeze -> stamp(canvas, SQUEEZE, col - 4, row - 3, e.side > 0)
                else -> stamp(canvas, if (e.arch > 0) ARCH else NAP, col - 5, row - 2, false)
            }
            return
        }
        val w = e.w / cell / 2
        val h = max(1f, e.h * (1 - other * 1.7f) / cell / 2)
        val wide = w.toInt() + 1
        val tall = h.toInt() + 1
        for (r in -tall..tall) {
            var from = 0
            var on = false
            for (c in -wide..wide + 1) {
                val lit = c <= wide && inside(c + .5f, r + .5f, w, h, e)
                if (lit && !on) from = c
                if (!lit && on) run(canvas, col + from, col + c, row + r)
                on = lit
            }
        }
    }

    private fun inside(x: Float, y: Float, w: Float, h: Float, e: Eye): Boolean {
        val ax = abs(x)
        val ay = abs(y)
        if (ax > w || ay > h) return false
        val r = min(w, h) * .8f
        val cx = ax - (w - r)
        val cy = ay - (h - r)
        if (cx > 0 && cy > 0 && cx * cx + cy * cy > r * r) return false
        val out = (x * e.side / w + 1) / 2
        val slope = max(0f, e.slant) * (1 - out) + max(0f, -e.slant) * out
        if (y < -h + 2 * h * (e.lid + slope * 1.25f)) return false
        if (y > h * (1 - 2 * e.low)) return false
        if (e.smile > .01f) {
            val top = h * (1 - 2 * e.smile)
            val ry = (3 * h - top) / 2
            val dx = x / (w * 1.3f)
            val dy = (y - top - ry) / ry
            if (dx * dx + dy * dy < 1) return false
        }
        return true
    }

    private fun run(canvas: Canvas, from: Int, to: Int, row: Int) =
        canvas.drawRect(from * cell.toFloat(), row * cell.toFloat(), to * cell.toFloat(), (row + 1) * cell.toFloat(), dots)

    private fun stamp(canvas: Canvas, rows: Array<String>, col: Int, row: Int, flip: Boolean) {
        for (r in rows.indices) {
            val s = rows[r]
            var from = -1
            for (c in 0..s.length) {
                val lit = c < s.length && s[if (flip) s.length - 1 - c else c] == '#'
                if (lit && from < 0) from = c
                if (!lit && from >= 0) {
                    run(canvas, col + from, col + c, row + r)
                    from = -1
                }
            }
        }
    }

    private fun spiral(canvas: Canvas, col: Int, row: Int, turn: Int, side: Int) {
        val n = CURL.size - 1
        for (r in 0..n) for (c in 0..n) {
            val x = if (side < 0) n - c else c
            val lit = when (turn) { 0 -> CURL[r][x]; 1 -> CURL[n - x][r]; 2 -> CURL[n - r][n - x]; else -> CURL[x][n - r] }
            if (lit == '#') run(canvas, col + c, col + c + 1, row + r)
        }
    }

    /** 하트나 물방울 같은 덧그림. x, y는 판 가운데에서 잰 거리. */
    fun mark(canvas: Canvas, rows: Array<String>, x: Float, y: Float, tint: Int) {
        dots.color = tint
        stamp(canvas, rows, (x / cell - rows[0].length / 2f).roundToInt(), (y / cell - rows.size / 2f).roundToInt(), false)
    }

    override fun mouth(canvas: Canvas, x: Float, y: Float, u: Float, open: Float) {
        dots.color = main
        val row = (y / cell).roundToInt() - 1
        run(canvas, -2, 2, row)
        if (open > .4f) run(canvas, -2, 2, row + 1)
    }

    companion object {
        val HEART = arrayOf("#.#", "###", ".#.")
        val STAR = arrayOf(".#.", "###", ".#.")
        val STAR_BIG = arrayOf("..#..", "..#..", "##.##", "..#..", "..#..")
        val DROP = arrayOf("#", "#")
        val DROP_BIG = arrayOf(".#.", "###", "###")
        val BLUSH = arrayOf("#.#.", ".#.#")
        val ZED = arrayOf("####", "..#.", ".#..", "####")
        val PIXEL = arrayOf("#")
        val WAVE = arrayOf(".#", "#.", ".#", "#.")
        val TONGUE = arrayOf("##", "##")
        private val BIG_HEART = arrayOf(".###..###.", "##########", "##########", "##########", ".########.", "..######..", "...####...", "....##....")
        private val BIG_HEART_IN = arrayOf("..........", ".###..###.", ".########.", ".########.", "..######..", "...####...", "....##....")
        private val ARCH = arrayOf("...####...", "..######..", ".##....##.", "##......##")
        private val NAP = arrayOf("##......##", ".##....##.", "..######..", "...####...")
        private val SQUEEZE = arrayOf("##......", "..##....", "....##..", "......##", "....##..", "..##....", "##......")
        private val CURL = arrayOf("#########", "........#", "#######.#", "#.....#.#", "#.###.#.#", "#.#...#.#", "#.#####.#", "#.......#", "#########")
    }
}

internal fun faceStyles() = linkedMapOf("round" to RoundFace(), "dot" to DotFace(),
    "line" to LineFace(), "cat" to CatFace(), "big" to BigFace())
