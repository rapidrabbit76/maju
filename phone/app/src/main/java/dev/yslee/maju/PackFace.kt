package dev.yslee.maju

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Path
import android.graphics.PorterDuff
import android.graphics.PorterDuffXfermode
import android.graphics.Rect
import android.graphics.RectF
import java.io.InputStream
import java.util.zip.ZipInputStream
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min
import org.json.JSONArray
import org.json.JSONObject

/** 그림으로 만든 얼굴. 서버가 다듬어 보낸 zip을 그대로 읽는다. 규격은 docs/faces.md에 있다. */
internal class PackFace(private val m: JSONObject, private val images: Map<String, Bitmap>) :
    FaceStyle(Color.parseColor(m.getString("tint")), 1.35f * m.optDouble("size", 1.0).toFloat() * m.optDouble("ratio", 1.0).toFloat(), 1.35f * m.optDouble("size", 1.0).toFloat()) {
    /** 화면 전체를 그림으로 채우는 얼굴. */
    val whole = m.getString("kind") == "full"
    override val space = if (whole) null else m.optDouble("gap", 1.12).toFloat()
    /** 지금 짓는 표정의 이름. */
    var mood = "neutral"
    private val back = Color.parseColor(m.getString("back"))
    private val backdrop = images[m.optString("backdrop")]
    private val moods = m.getJSONObject("moods")
    private val parts = m.optJSONObject("parts") ?: JSONObject()
    private val gaze = m.optDouble("gaze", .16).toFloat()
    private val hooded = m.optBoolean("lids", true)
    private val cover = m.optString("fit") != "contain"
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG or Paint.FILTER_BITMAP_FLAG)
    private val over = Paint(paint).apply { xfermode = PorterDuffXfermode(PorterDuff.Mode.SRC_ATOP) }
    private val from = Rect()
    private val to = RectF()

    private fun own(name: String): Bitmap? = moods.optJSONObject(mood)?.optString(name)?.let { images[it] }

    private fun part(name: String): Bitmap? = own(name) ?: images[parts.optString(name)]

    /** 얼굴 뒤를 화면 끝까지 채운다. */
    fun behind(canvas: Canvas, w: Float, h: Float, near: Float) {
        if (near <= .01f) return
        val a = (near * 255).toInt()
        if (back != Color.BLACK) canvas.drawColor(Color.argb(a, Color.red(back), Color.green(back), Color.blue(back)))
        backdrop?.let {
            to.set(0f, 0f, w, h)
            place(canvas, it, to, true, a)
        }
    }

    /** 비율을 지키며 채운다. fill이면 넘치는 곳을 자르고, 아니면 다 보이게 줄인다. */
    private fun place(canvas: Canvas, b: Bitmap, into: RectF, fill: Boolean, alpha: Int = 255, more: Float = 1f) {
        val k = if (fill) max(into.width() / b.width, into.height() / b.height) else min(into.width() / b.width, into.height() / b.height) * more
        val w = into.width() / k
        val h = into.height() / k
        paint.alpha = alpha
        if (fill) {
            from.set(((b.width - w) / 2).toInt(), ((b.height - h) / 2).toInt(), ((b.width + w) / 2).toInt(), ((b.height + h) / 2).toInt())
            canvas.drawBitmap(b, from, into, paint)
        } else {
            val x = into.centerX()
            val y = into.centerY()
            box.set(x - b.width * k / 2, y - b.height * k / 2, x + b.width * k / 2, y + b.height * k / 2)
            canvas.drawBitmap(b, null, box, paint)
        }
        paint.alpha = 255
    }

    private fun frames(look: JSONObject, name: String): JSONArray? = look.optJSONArray(name)

    /** 화면 전체 얼굴. 움직이는 그림이면 true. */
    fun draw(canvas: Canvas, at: RectF, t: Long, blink: Boolean, talking: Boolean, gx: Float, gy: Float): Boolean {
        val look = moods.optJSONObject(mood) ?: (if (mood == "asleep") moods.optJSONObject("sleepy") else null) ?: moods.getJSONObject("neutral")
        val list = (if (blink) frames(look, "blink") else null) ?: (if (talking) frames(look, "talk") else null) ?: look.getJSONArray("image")
        val step = (1000 / look.optDouble("fps", 8.0)).toLong()
        val image = images[list.getString((t / step % list.length()).toInt())] ?: return false
        canvas.save()
        canvas.clipRect(at)
        if (cover) {
            // 시선을 따라 조금 움직인다. 가장자리가 보이지 않게 그만큼 키운다.
            val x = at.width() * .025f
            val y = at.height() * .025f
            to.set(at.left - x + gx * x, at.top - y + gy * y, at.right + x + gx * x, at.bottom + y + gy * y)
        } else to.set(at)
        // 폰을 세워 옆이 많이 잘릴 그림은 덜 키워서 눈이 화면 밖으로 나가지 않게 한다.
        val wide = max(to.width() / image.width, to.height() / image.height)
        val whole = min(to.width() / image.width, to.height() / image.height)
        place(canvas, image, to, cover && wide < whole * 1.35f, 255, if (cover) 1.12f else 1f)
        canvas.restore()
        return list.length() > 1
    }

    override fun eye(canvas: Canvas, e: Eye, t: Long) {
        val mine = own("eye")
        val closed = if (e.side > 0) part("closed_right") ?: part("closed") else part("closed")
        val flip = e.side > 0 && part("closed_right") == null
        if (closed != null && (e.closing || mine == null && abs(e.arch) > .5f)) return stamp(canvas, closed, e.w, e.w * closed.height / closed.width, flip)
        if (mine == null) return super.eye(canvas, e, t)
        val b = if (e.side > 0) own("right") ?: mine else mine
        val wide = e.open * b.width / b.height
        layer(canvas, e, b, wide, e.h, e.side > 0 && own("right") == null, own("pupil"))
    }

    override fun open(canvas: Canvas, e: Eye, t: Long) {
        val eye = images[parts.optString("eye")] ?: return
        val right = images[parts.optString("right")]
        if (e.changed()) {
            box.set(-e.w / 2 - 2, -e.h / 2 - 2, e.w / 2 + 2, e.h / 2 + 2)
            e.a.rewind()
            e.a.addRect(box, Path.Direction.CW)
            if (hooded) lids(e.a, e)
        }
        canvas.save()
        canvas.clipPath(e.a)
        layer(canvas, e, if (e.side > 0) right ?: eye else eye, e.w, e.h, e.side > 0 && right == null, images[parts.optString("pupil")])
        canvas.restore()
    }

    /** 눈동자는 눈 그림이 있는 곳에만 보인다. */
    private fun layer(canvas: Canvas, e: Eye, eye: Bitmap, w: Float, h: Float, flip: Boolean, pupil: Bitmap?) {
        if (pupil == null) return stamp(canvas, eye, w, h, flip)
        val saved = canvas.saveLayer(-w / 2, -h / 2, w / 2, h / 2, null)
        stamp(canvas, eye, w, h, flip)
        val pw = w * pupil.width / eye.width * e.pupil
        val ph = h * pupil.height / eye.height * e.pupil
        val x = e.gx * w * gaze
        val y = e.gy * h * gaze
        to.set(x - pw / 2, y - ph / 2, x + pw / 2, y + ph / 2)
        canvas.drawBitmap(pupil, null, to, over)
        canvas.restoreToCount(saved)
    }

    private fun stamp(canvas: Canvas, b: Bitmap, w: Float, h: Float, flip: Boolean) {
        canvas.save()
        if (flip) canvas.scale(-1f, 1f)
        to.set(-w / 2, -h / 2, w / 2, h / 2)
        canvas.drawBitmap(b, null, to, paint)
        canvas.restore()
    }

    private fun lips(canvas: Canvas, b: Bitmap, x: Float, y: Float, u: Float, open: Float) {
        val eye = images[parts.optString("eye")] ?: return
        val k = u * tall / eye.height
        canvas.save()
        canvas.translate(x, y)
        stamp(canvas, b, b.width * k, b.height * k * (.75f + .25f * open), false)
        canvas.restore()
    }

    override fun mouth(canvas: Canvas, x: Float, y: Float, u: Float, open: Float) {
        val b = (if (open > .4f) part("talk") else null) ?: part("mouth") ?: part("talk") ?: return super.mouth(canvas, x, y, u, open)
        lips(canvas, b, x, y + u * .3f, u, if (part("talk") != null) 1f else open)
    }

    override val room = if (parts.has("mouth")) .5f else 0f

    override fun idle(canvas: Canvas, x: Float, y: Float, half: Float, gap: Float, u: Float) {
        part("mouth")?.let { lips(canvas, it, x, y + half + u * .3f, u, 1f) }
    }

    companion object {
        fun read(from: InputStream): PackFace {
            var face: JSONObject? = null
            val images = HashMap<String, Bitmap>()
            ZipInputStream(from).use { zip ->
                while (true) {
                    val e = zip.nextEntry ?: break
                    val bytes = zip.readBytes()
                    if (e.name == "face.json") face = JSONObject(String(bytes)) else BitmapFactory.decodeByteArray(bytes, 0, bytes.size)?.let { images[e.name] = it }
                }
            }
            return PackFace(checkNotNull(face), images)
        }
    }
}
