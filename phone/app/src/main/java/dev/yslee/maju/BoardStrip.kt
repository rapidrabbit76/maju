package dev.yslee.maju

import android.content.Context
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.os.SystemClock
import android.text.TextUtils
import android.view.Gravity
import android.view.View
import android.widget.LinearLayout
import android.widget.TextView
import org.json.JSONArray

/** 이 Mac의 에이전트들이 무엇을 하는지 얼굴 위에 작게 보여준다. 두드리면 끝난 것을 치운다. */
class BoardStrip(context: Context, clear: () -> Unit) : LinearLayout(context) {
    private class Item(val project: String, val state: String, val since: Long, val id: Int)
    /** 방금 적은 기억을 눌러 지울 때. */
    var drop: (Int) -> Unit = {}

    private val d = resources.displayMetrics.density
    private var items = listOf<Item>()
    private val tick = object : Runnable {
        override fun run() {
            draw()
            postDelayed(this, 20_000)
        }
    }
    var portrait = false
        set(value) {
            if (field == value) return
            field = value
            draw()
        }
    val filled get() = items.isNotEmpty()

    init {
        gravity = Gravity.CENTER
        contentDescription = context.getString(R.string.board)
        setOnClickListener { clear() }
    }

    fun show(list: JSONArray) {
        val now = SystemClock.elapsedRealtime()
        items = List(list.length()) { list.getJSONObject(it) }.map { Item(it.getString("project"), it.getString("state"), now - it.getLong("ago") * 1000, it.optInt("id")) }
        draw()
    }

    override fun onAttachedToWindow() {
        super.onAttachedToWindow()
        postDelayed(tick, 20_000)
    }

    override fun onDetachedFromWindow() {
        removeCallbacks(tick)
        super.onDetachedFromWindow()
    }

    private fun draw() {
        removeAllViews()
        val most = if (portrait) 2 else 3
        for (i in items.take(most)) addView(if (i.state == "memo") memo(i) else pill(i), LayoutParams(LayoutParams.WRAP_CONTENT, dp(34)).apply { marginStart = dp(4); marginEnd = dp(4) })
        if (items.size > most) addView(text("+${items.size - most}", MUTED), LayoutParams(LayoutParams.WRAP_CONTENT, dp(34)).apply { marginStart = dp(4) })
    }

    /** 방금 적은 기억. 누르면 지운다. */
    private fun memo(i: Item) = LinearLayout(context).apply {
        gravity = Gravity.CENTER_VERTICAL
        setPadding(dp(12), 0, dp(12), 0)
        background = GradientDrawable().apply {
            setColor(Color.rgb(34, 33, 42))
            cornerRadius = 17 * d
            setStroke(dp(1), GREEN)
        }
        contentDescription = context.getString(R.string.memo_drop, i.project)
        addView(text(context.getString(R.string.memo), GREEN))
        addView(text(i.project, Color.WHITE).apply { maxWidth = dp(if (portrait) 150 else 300) }, LayoutParams(LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT).apply { marginStart = dp(8) })
        addView(text("✕", MUTED), LayoutParams(LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT).apply { marginStart = dp(10) })
        setOnClickListener { drop(i.id) }
    }

    private fun pill(i: Item) = LinearLayout(context).apply {
        gravity = Gravity.CENTER_VERTICAL
        setPadding(dp(12), 0, dp(12), 0)
        background = GradientDrawable().apply {
            setColor(Color.rgb(34, 33, 42))
            cornerRadius = 17 * d
            if (i.state == "wait") setStroke(dp(2), AMBER)
        }
        addView(View(context).apply {
            background = GradientDrawable().apply {
                shape = GradientDrawable.OVAL
                setColor(when (i.state) { "wait" -> AMBER; "failed" -> RED; "done" -> GREEN; else -> BLUE })
            }
        }, LayoutParams(dp(9), dp(9)).apply { marginEnd = dp(8) })
        addView(text(i.project, Color.WHITE).apply { maxWidth = dp(if (portrait) 84 else 120) })
        val minutes = (SystemClock.elapsedRealtime() - i.since) / 60_000
        val state = context.getString(when (i.state) { "wait" -> R.string.board_wait; "failed" -> R.string.board_failed; "done" -> R.string.board_done; else -> R.string.board_work })
        addView(text(if (i.state == "work" && minutes > 0) context.getString(R.string.minutes, minutes.toInt()) else state, MUTED), LayoutParams(LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT).apply { marginStart = dp(7) })
    }

    private fun text(value: String, tint: Int) = TextView(context).apply {
        text = value
        textSize = 14f
        maxLines = 1
        ellipsize = TextUtils.TruncateAt.END
        gravity = Gravity.CENTER_VERTICAL
        setTextColor(tint)
    }

    private fun dp(v: Int) = (v * d).toInt()

    private companion object {
        val AMBER = Color.rgb(255, 200, 60)
        val RED = Color.rgb(255, 110, 100)
        val GREEN = Color.rgb(62, 214, 120)
        val BLUE = Color.rgb(110, 170, 255)
        val MUTED = Color.rgb(172, 170, 186)
    }
}
