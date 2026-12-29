package dev.yslee.maju

import android.content.Context
import android.content.res.ColorStateList
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Path
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.text.TextUtils
import android.util.Base64
import android.view.Gravity
import android.view.View
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.widget.Button
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.ScrollView
import android.widget.TextView
import kotlin.math.max
import kotlin.math.min
import org.json.JSONArray
import org.json.JSONObject

/** 에이전트가 띄우는 화면. 같은 화면이 다시 오면 읽던 자리를 지키며 바꾼다. */
class ScreenPanel(context: Context, private val press: (String, String) -> Unit, private val close: (String) -> Unit) : LinearLayout(context) {
    private val d = resources.displayMetrics.density
    private var item: JSONObject? = null
    private var key = ""
    private var scroll: ScrollView? = null
    private var levels = listOf<Int>()

    val filled get() = item != null

    init {
        orientation = VERTICAL
        isClickable = true
        setPadding(dp(20), dp(14), dp(20), dp(16))
        background = GradientDrawable().apply {
            setColor(BACK)
            cornerRadius = 22 * d
        }
        visibility = GONE
    }

    /** 새 화면이면 true. */
    fun show(next: JSONObject?): Boolean {
        val fresh = next != null && next.getString("key") != key
        val at = if (fresh) 0 else scroll?.scrollY ?: 0
        val before = if (fresh) listOf() else levels
        item = next
        key = next?.getString("key") ?: ""
        removeAllViews()
        levels = listOf()
        if (next == null) return false
        val blocks = next.getJSONArray("blocks").let { a -> List(a.length()) { a.getJSONObject(it) } }

        val mine = key
        addView(LinearLayout(context).apply {
            gravity = Gravity.CENTER_VERTICAL
            addView(LinearLayout(context).apply {
                orientation = VERTICAL
                addView(label(next.getString("by"), 13f, MUTED).apply { oneLine() })
                addView(label(next.getString("title"), 23f, Color.WHITE, true).apply {
                    maxLines = 2
                    ellipsize = TextUtils.TruncateAt.END
                })
            }, LayoutParams(0, WRAP_CONTENT, 1f))
            addView(label("✕", 22f, MUTED).apply {
                gravity = Gravity.CENTER
                contentDescription = context.getString(R.string.close_screen)
                setOnClickListener { close(mine) }
            }, LayoutParams(dp(52), dp(52)))
        })

        val body = LinearLayout(context).apply { orientation = VERTICAL }
        for (b in blocks) if (b.getString("type") != "buttons") body.addView(draw(b, before), LayoutParams(MATCH_PARENT, WRAP_CONTENT).apply { topMargin = dp(12) })
        scroll = ScrollView(context).apply {
            isVerticalFadingEdgeEnabled = true
            setFadingEdgeLength(dp(24))
            addView(body)
            post { scrollTo(0, at) }
        }
        addView(scroll, LayoutParams(MATCH_PARENT, 0, 1f))

        val buttons = blocks.firstOrNull { it.getString("type") == "buttons" }?.getJSONArray("items")?.texts().orEmpty()
        for ((i, pair) in buttons.chunked(2).withIndex()) addView(LinearLayout(context).apply {
            for ((j, text) in pair.withIndex()) addView(button(text, i + j == 0, mine), LayoutParams(0, WRAP_CONTENT, 1f).apply { if (j > 0) marginStart = dp(8) })
        }, LayoutParams(MATCH_PARENT, WRAP_CONTENT).apply { topMargin = dp(if (i == 0) 10 else 2) })
        return fresh
    }

    private fun draw(b: JSONObject, before: List<Int>): View = when (b.getString("type")) {
        "text" -> label(b.getString("text"), 18f, SOFT).apply { setLineSpacing(0f, 1.15f) }
        "number" -> LinearLayout(context).apply {
            orientation = VERTICAL
            addView(label(b.getString("value"), 54f, Color.WHITE, true).apply {
                maxLines = 1
                setAutoSizeTextTypeUniformWithConfiguration(26, 54, 2, android.util.TypedValue.COMPLEX_UNIT_SP)
            }, LayoutParams(MATCH_PARENT, dp(66)))
            if (b.getString("label").isNotEmpty()) addView(label(b.getString("label"), 16f, MUTED))
        }
        "list" -> LinearLayout(context).apply {
            orientation = VERTICAL
            for ((i, text) in b.getJSONArray("items").texts().withIndex()) addView(LinearLayout(context).apply {
                addView(label("•", 18f, GREEN, true), LayoutParams(dp(20), WRAP_CONTENT))
                addView(label(text, 18f, SOFT), LayoutParams(0, WRAP_CONTENT, 1f))
            }, LayoutParams(MATCH_PARENT, WRAP_CONTENT).apply { if (i > 0) topMargin = dp(6) })
        }
        "table" -> table(b.getJSONArray("rows"))
        "progress" -> LinearLayout(context).apply {
            orientation = VERTICAL
            val value = b.getDouble("value").toInt()
            val old = before.getOrNull(levels.size)
            levels = levels + value
            addView(LinearLayout(context).apply {
                gravity = Gravity.BOTTOM
                addView(label(b.getString("label"), 17f, SOFT), LayoutParams(0, WRAP_CONTENT, 1f))
                addView(label("$value%", 20f, Color.WHITE, true))
            })
            addView(ProgressBar(context, null, android.R.attr.progressBarStyleHorizontal).apply {
                max = 100
                progressDrawable = context.getDrawable(R.drawable.level)
                progress = old ?: value
                if (old != null) setProgress(value, true)
            }, LayoutParams(MATCH_PARENT, dp(12)).apply { topMargin = dp(8) })
        }
        "chart" -> LinearLayout(context).apply {
            orientation = VERTICAL
            if (b.getString("label").isNotEmpty()) addView(label(b.getString("label"), 15f, MUTED))
            val values = b.getJSONArray("values")
            addView(Chart(context, List(values.length()) { values.getDouble(it).toFloat() }, b.getJSONArray("labels").texts(), b.getString("style") == "bar"),
                LayoutParams(MATCH_PARENT, dp(130)).apply { topMargin = dp(6) })
        }
        "image" -> ImageView(context).apply {
            val raw = Base64.decode(b.getString("data"), Base64.DEFAULT)
            setImageBitmap(BitmapFactory.decodeByteArray(raw, 0, raw.size))
            adjustViewBounds = true
            scaleType = ImageView.ScaleType.FIT_CENTER
            maxHeight = dp(420)
        }
        else -> label(context.getString(R.string.unknown_block), 15f, MUTED)
    }

    private fun table(rows: JSONArray) = LinearLayout(context).apply {
        orientation = VERTICAL
        val all = List(rows.length()) { rows.getJSONArray(it).texts() }
        // 숫자가 든 칸은 오른쪽에 맞춰야 견주기 쉽다.
        val right = all[0].indices.map { c -> all.size > 1 && all.drop(1).all { it[c].isEmpty() || it[c].first().run { isDigit() || this in "-+$₩" } } }
        val wide = all[0].indices.map { c -> all.maxOf { it[c].length }.coerceIn(3, 14).toFloat() }
        for ((r, row) in all.withIndex()) {
            if (r > 0) addView(View(context).apply { setBackgroundColor(LINE) }, LayoutParams(MATCH_PARENT, max(1, dp(1))))
            addView(LinearLayout(context).apply {
                setPadding(0, dp(6), 0, dp(6))
                for ((c, text) in row.withIndex()) addView(label(text, if (r == 0) 14f else 17f, if (r == 0) MUTED else SOFT).apply {
                    gravity = if (right[c]) Gravity.END else Gravity.START
                }, LayoutParams(0, WRAP_CONTENT, wide[c]).apply { if (c > 0) marginStart = dp(10) })
            })
        }
    }

    private fun button(value: String, strong: Boolean, mine: String) = Button(context).apply {
        filterTouchesWhenObscured = true
        text = value
        isAllCaps = false
        textSize = 18f
        maxLines = 2
        minHeight = dp(56)
        stateListAnimator = null
        backgroundTintList = ColorStateList.valueOf(if (strong) GREEN else Color.rgb(58, 56, 70))
        setTextColor(if (strong) Color.BLACK else Color.WHITE)
        setOnClickListener {
            // 두 번 눌리지 않게 잠깐 막는다. 화면이 그대로 남을 수도 있어 다시 풀어 준다.
            isEnabled = false
            alpha = .5f
            postDelayed({ isEnabled = true; alpha = 1f }, 1500)
            press(mine, value)
        }
    }

    private fun label(value: String, size: Float, tint: Int, bold: Boolean = false) = TextView(context).apply {
        text = value
        textSize = size
        setTextColor(tint)
        if (bold) typeface = Typeface.DEFAULT_BOLD
    }

    private fun TextView.oneLine() {
        maxLines = 1
        ellipsize = TextUtils.TruncateAt.END
    }

    private fun JSONArray.texts() = List(length()) { getString(it) }
    private fun dp(v: Int) = (v * d).toInt()

    private class Chart(context: Context, private val values: List<Float>, private val labels: List<String>, private val bar: Boolean) : View(context) {
        private val d = resources.displayMetrics.density
        private val paint = Paint(Paint.ANTI_ALIAS_FLAG)
        private val text = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            color = MUTED
            textSize = 13 * resources.displayMetrics.scaledDensity
        }

        override fun onDraw(canvas: Canvas) {
            val low = if (bar) min(0f, values.min()) else values.min()
            val high = if (bar) max(0f, values.max()) else values.max()
            val span = (high - low).takeIf { it > 0 } ?: 1f
            val side = max(text.measureText(plain(high)), text.measureText(plain(low))) + 10 * d
            val foot = if (labels.isEmpty()) 6 * d else text.textSize + 10 * d
            val top = text.textSize
            val wide = width - side
            val tall = height - foot - top
            val step = wide / values.size
            fun x(i: Int) = side + step * (i + .5f)
            fun y(v: Float) = if (high == low && !bar) top + tall / 2 else top + tall * (high - v) / span

            canvas.drawText(plain(high), 0f, top + text.textSize * .35f, text)
            if (high != low) canvas.drawText(plain(low), 0f, top + tall + text.textSize * .1f, text)
            paint.color = LINE
            paint.strokeWidth = d
            canvas.drawLine(side, y(if (bar) 0f else low), width.toFloat(), y(if (bar) 0f else low), paint)
            paint.color = GREEN
            if (bar) {
                val half = min(step * .34f, 20 * d)
                for ((i, v) in values.withIndex()) {
                    paint.alpha = if (i == values.lastIndex) 255 else 130
                    canvas.drawRoundRect(x(i) - half, min(y(v), y(0f)), x(i) + half, max(y(v), y(0f)), 4 * d, 4 * d, paint)
                }
            } else {
                paint.style = Paint.Style.STROKE
                paint.strokeWidth = 3 * d
                paint.strokeJoin = Paint.Join.ROUND
                paint.strokeCap = Paint.Cap.ROUND
                canvas.drawPath(Path().apply { for ((i, v) in values.withIndex()) if (i == 0) moveTo(x(i), y(v)) else lineTo(x(i), y(v)) }, paint)
                paint.style = Paint.Style.FILL
                canvas.drawCircle(x(values.lastIndex), y(values.last()), 5 * d, paint)
            }
            paint.alpha = 255
            // 겹치지 않을 만큼만 적는다. 마지막 것은 늘 적는다.
            val room = (labels.maxOfOrNull { text.measureText(it) } ?: 0f) + 8 * d
            val every = max(1, kotlin.math.ceil(room / step).toInt())
            for ((i, name) in labels.withIndex()) if ((labels.lastIndex - i) % every == 0) {
                val w = text.measureText(name)
                canvas.drawText(name, (x(i) - w / 2).coerceIn(0f, max(0f, width - w)), height - 4 * d, text)
            }
        }

        private fun plain(v: Float) = if (v == v.toLong().toFloat()) "%,d".format(v.toLong()) else "%,.1f".format(v)
    }

    private companion object {
        val BACK = Color.rgb(24, 23, 30)
        val SOFT = Color.rgb(226, 224, 236)
        val MUTED = Color.rgb(158, 155, 174)
        val LINE = Color.rgb(52, 50, 64)
        val GREEN = Color.rgb(62, 214, 120)
    }
}
