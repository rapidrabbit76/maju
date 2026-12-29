package dev.yslee.maju

import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Path
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sin

/** 눈 둘레에 덧그리는 하트, 반짝임, 눈물, 땀, 김. 시간만으로 자리가 정해져서 따로 기억하는 것이 없다. */
internal class FaceExtras {
    private val fill = Paint(Paint.ANTI_ALIAS_FLAG)
    private val line = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeCap = Paint.Cap.ROUND
        strokeJoin = Paint.Join.ROUND
    }
    private val wave = Path()
    private val star = Path().apply {
        moveTo(0f, -1f)
        quadTo(.14f, -.14f, 1f, 0f)
        quadTo(.14f, .14f, 0f, 1f)
        quadTo(-.14f, .14f, -1f, 0f)
        quadTo(-.14f, -.14f, 0f, -1f)
        close()
    }
    private val drop = Path().apply {
        moveTo(0f, -1f)
        cubicTo(.14f, -.55f, .66f, -.05f, .66f, .38f)
        cubicTo(.66f, .76f, .36f, 1f, 0f, 1f)
        cubicTo(-.36f, 1f, -.66f, .76f, -.66f, .38f)
        cubicTo(-.66f, -.05f, -.14f, -.55f, 0f, -1f)
        close()
    }
    private val zed = Path().apply {
        moveTo(-.7f, -.8f)
        lineTo(.7f, -.8f)
        lineTo(-.7f, .8f)
        lineTo(.7f, .8f)
    }
    private val drops = Color.rgb(158, 218, 255)
    private val gold = Color.rgb(255, 222, 110)
    private val smoke = Color.rgb(255, 170, 132)

    /** 눈물이 떨어질 수 있는 깊이. 자막에 닿지 않게 한다. */
    var floor = 0f

    private fun part(t: Long, period: Int, shift: Float): Float {
        val v = (t % period) / period.toFloat() + shift
        return v - v.toInt()
    }

    private fun stamp(canvas: Canvas, path: Path, x: Float, y: Float, r: Float, tint: Int, alpha: Float, paint: Paint = fill) {
        if (r <= .5f || alpha <= .02f) return
        paint.color = tint
        paint.alpha = (255 * min(alpha, 1f)).toInt()
        canvas.save()
        canvas.translate(x, y)
        canvas.scale(r, r)
        canvas.drawPath(path, paint)
        canvas.restore()
    }

    /** u는 눈 너비, high는 눈 높이 절반, out은 가운데에서 눈 바깥 끝까지. */
    fun draw(canvas: Canvas, style: FaceStyle, p: FloatArray, t: Long, u: Float, gap: Float, high: Float, out: Float, gx: Float, gy: Float) {
        val led = style as? DotFace
        val hearts = p[Part.HEARTS]
        if (hearts > .03f) for (i in 0..3) {
            val k = part(t, 2600, i * .25f)
            val side = if (i % 2 == 0) -1 else 1
            val x = side * (out + u * (if (i < 2) .15f else -.12f)) + sin(k * 7 + i) * u * .06f
            val y = -high * .35f - k * (high * .5f + u * .5f)
            val r = u * (.09f + .04f * (i % 3)) * min(1f, k * 5) * hearts
            val fade = min(1f, (1 - k) * 3)
            if (led != null) { if (fade > .4f) led.mark(canvas, DotFace.HEART, x, y, PINK) }
            else stamp(canvas, FaceStyle.HEART, x, y, r, PINK, fade)
        }
        val stars = p[Part.STARS]
        if (stars > .03f) for (i in 0..3) {
            if (stars < .6f && i != 1) continue
            val k = part(t, 1500, i * .27f)
            val glow = sin(k * PI).toFloat()
            val side = if (i % 2 == 0) -1 else 1
            val x = side * (out + u * if (i < 2) .13f else .1f)
            val y = if (i < 2) -high - u * .06f else high * .62f
            val r = u * (if (i < 2) .19f else .12f) * glow * min(1f, stars * 1.6f)
            if (led != null) { if (glow > .35f) led.mark(canvas, if (glow > .75f && i < 2) DotFace.STAR_BIG else DotFace.STAR, x, y, gold) }
            else stamp(canvas, star, x, y, r, gold, 1f)
        }
        val blush = p[Part.BLUSH]
        if (blush > .03f) for (side in -1..1 step 2) {
            val x = side * (gap + u * .36f) + gx * .5f
            val y = min(high + u * .13f + gy * .5f, floor - u * if (led != null) .16f else .09f)
            if (led != null) { if (blush > .4f) led.mark(canvas, DotFace.BLUSH, x, y, PINK) }
            else {
                line.color = PINK
                line.alpha = (235 * min(1f, blush)).toInt()
                line.strokeWidth = u * .035f
                for (i in -1..1) canvas.drawLine(x + i * u * .11f + u * .03f, y - u * .05f, x + i * u * .11f - u * .03f, y + u * .05f, line)
            }
        }
        val tears = p[Part.TEARS]
        if (tears > .03f) for (side in -1..1 step 2) for (i in 0..1) {
            val k = part(t, 1500, i * .5f + if (side > 0) .22f else 0f)
            val x = side * (gap + u * .2f) + gx
            val top = high * .8f + gy
            val y = min(top + k * k * u * 1.1f, floor - u * if (led != null) .26f else .15f)
            val r = u * .13f * min(1f, k * 6) * tears
            val fade = min(1f, (1 - k) * 4)
            if (led != null) { if (tears > .4f) led.mark(canvas, if (i == 0) DotFace.DROP_BIG else DotFace.DROP, x, y, WATER) }
            else stamp(canvas, drop, x, y, r, WATER, fade)
        }
        val sweat = p[Part.SWEAT]
        if (sweat > .03f) for (side in -1..1 step 2) {
            val k = part(t, 2300, if (side > 0) .45f else 0f)
            val x = side * (out + u * .17f)
            val y = -high * .75f - u * .1f + k * k * (high + u * .3f)
            val r = u * .17f * min(1f, k * 5) * sweat
            if (led != null) led.mark(canvas, DotFace.DROP_BIG, x, y, drops)
            else stamp(canvas, drop, x, y, r, drops, min(1f, (1 - k) * 4))
        }
        val steam = p[Part.STEAM]
        if (steam > .03f) for (i in -1..1) {
            val k = part(t, 2400, (i + 1) * .37f)
            val x = i * gap * 1.02f
            val y = -high - u * .16f - k * u * .3f
            val fade = sin(k * PI).toFloat() * steam
            if (led != null) { if (fade > .3f) led.mark(canvas, DotFace.WAVE, x, y, smoke) }
            else {
                val tall = u * .34f
                val sway = u * .07f
                wave.rewind()
                wave.moveTo(x, y)
                wave.cubicTo(x + sway * 2, y - tall * .3f, x - sway * 2, y - tall * .55f, x + sway * .4f, y - tall)
                line.color = smoke
                line.alpha = (220 * fade).toInt()
                line.strokeWidth = u * .055f
                canvas.drawPath(wave, line)
            }
        }
        val dots = p[Part.DOTS]
        if (dots > .03f) for (i in 0..2) {
            val k = part(t, 1500, 1f - i * .18f)
            val lit = .3f + .7f * max(0f, sin(k * PI * 2).toFloat())
            val x = out + u * (i * .15f - .04f)
            val y = -high - u * (.08f + i * .07f)
            if (led != null) led.mark(canvas, DotFace.PIXEL, x, y, mix(Color.rgb(60, 60, 78), GREEN, lit))
            else {
                fill.color = GREEN
                fill.alpha = (255 * lit * min(1f, dots)).toInt()
                canvas.drawCircle(x, y, u * (.045f + i * .014f), fill)
            }
        }
        val snore = p[Part.SNORE]
        if (snore > .5f) for (i in 0..1) {
            val k = part(t, 4200, i * .5f)
            val x = out * .8f + u * (.1f + k * .4f)
            val y = -u * .34f - k * u * .62f
            val fade = sin(k * PI).toFloat() * .75f
            if (led != null) { if (fade > .3f) led.mark(canvas, DotFace.ZED, x, y, mix(Color.BLACK, style.tint, fade)) }
            else {
                line.strokeWidth = .3f
                stamp(canvas, zed, x, y, u * (.07f + .07f * k), style.tint, fade, line)
            }
        }
    }

    /** 더워서 벌린 입과 내민 혀. */
    fun pant(canvas: Canvas, style: FaceStyle, x: Float, y: Float, u: Float, t: Long, amount: Float) {
        val puff = .5f + .5f * sin(t / 1000.0 * PI * 2 * 1.7).toFloat()
        if (style is DotFace) {
            style.mark(canvas, WIDE, x, y, HEAT)
            style.mark(canvas, if (puff > .5f) LONG else DotFace.TONGUE, x, y + style.cell * if (puff > .5f) 2f else 1.5f, PINK)
            return
        }
        val w = u * .27f * amount
        val h = u * (.16f + .11f * puff) * amount
        wave.rewind()
        wave.moveTo(x - w * .55f, y)
        wave.lineTo(x + w * .55f, y)
        wave.lineTo(x + w * .55f, y + h)
        wave.cubicTo(x + w * .55f, y + h + w * .75f, x - w * .55f, y + h + w * .75f, x - w * .55f, y + h)
        wave.close()
        fill.color = PINK
        canvas.drawPath(wave, fill)
        line.color = HEAT
        line.alpha = 255
        line.strokeWidth = u * .07f
        wave.rewind()
        wave.moveTo(x - w, y - w * .08f)
        wave.quadTo(x, y + w * .16f, x + w, y - w * .08f)
        canvas.drawPath(wave, line)
    }

    companion object {
        val GREEN = Color.rgb(62, 214, 120)
        private val WIDE = arrayOf("####")
        private val LONG = arrayOf("##", "##", "##")
    }
}
