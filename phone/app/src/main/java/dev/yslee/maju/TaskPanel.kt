package dev.yslee.maju

import android.content.Context
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.view.Gravity
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import org.json.JSONArray
import org.json.JSONObject

/** OpenCode 작업 카드. 시작과 허락은 여기 단추로만 된다. */
class TaskPanel(context: Context, private val press: (Int, String, String?) -> Unit, private val onShow: (Boolean) -> Unit) :
    LinearLayout(context) {
    private val d = resources.displayMetrics.density
    private var items = listOf<JSONObject>()
    private var closed = mutableSetOf<String>()
    private var drawn = ""

    init {
        orientation = VERTICAL
        isClickable = true
        val p = (18 * d).toInt()
        setPadding(p, p, p, p)
        background = GradientDrawable().apply {
            setColor(Color.rgb(24, 23, 30))
            cornerRadius = 22 * d
        }
        visibility = GONE
    }

    fun show(list: JSONArray) {
        items = List(list.length()) { list.getJSONObject(it) }
        render()
    }

    /** 닫아 둔 작업 카드를 다시 연다. */
    fun reopen(): Boolean {
        closed.clear()
        render()
        return visibility == VISIBLE
    }

    private fun mark(t: JSONObject) = "${t.getInt("id")}${t.getString("state")}${t.optJSONObject("ask") ?: ""}"

    private fun render() {
        val order = listOf("permission", "question", "confirm", "running", "done", "failed", "stopped")
        val t = items.filter { mark(it) !in closed && it.getString("state") in order }
            .minWithOrNull(compareBy<JSONObject> { order.indexOf(it.getString("state")) }.thenByDescending { it.getInt("id") })
        if (t == null) {
            visibility = GONE
            drawn = ""
            onShow(false)
            return
        }
        if (drawn == t.toString()) return
        drawn = t.toString()
        removeAllViews()
        val state = t.getString("state")
        val ask = t.optJSONObject("ask")
        val title = when (state) {
            "confirm" -> context.getString(R.string.task_confirm)
            "permission" -> context.getString(R.string.task_permission, ask?.optString("title"))
            "question" -> ask?.optString("title") ?: context.getString(R.string.task_question)
            "running" -> context.getString(R.string.task_running)
            "done" -> context.getString(R.string.task_done)
            "stopped" -> context.getString(R.string.task_stopped)
            else -> context.getString(R.string.task_failed)
        }
        addView(label(t.getString("project"), 14f, Color.rgb(150, 148, 165)))
        addView(label(title, 21f, if (state == "failed") Color.rgb(255, 130, 120) else Color.WHITE))
        val body = when (state) {
            "permission", "question" -> ask?.optString("text").orEmpty()
            "done", "failed" -> t.getString("result")
            "running" -> t.getString("instruction") + "\n\n" + t.getString("now")
            else -> t.getString("instruction")
        }
        val files = t.getJSONArray("files")
        val changed = if (state == "done" && files.length() > 0) "\n\n${context.getString(R.string.changed_files)}\n" + List(files.length()) { files.getString(it) }.joinToString("\n") else ""
        addView(ScrollView(context).apply { addView(label(body + changed, 16f, Color.rgb(214, 212, 224))) },
            LayoutParams(MATCH_PARENT, 0, 1f).apply { topMargin = (8 * d).toInt() })
        val id = t.getInt("id")
        val row = LinearLayout(context).apply { gravity = Gravity.END }
        fun add(text: String, strong: Boolean = false, action: () -> Unit) = row.addView(button(text, strong, action))
        when (state) {
            "confirm" -> { add(context.getString(R.string.cancel)) { press(id, "cancel", null) }; add(context.getString(R.string.start), true) { press(id, "start", null) } }
            "permission" -> { add(context.getString(R.string.reject)) { press(id, "reject", null) }; if (ask?.optBoolean("always") == true) add(context.getString(R.string.allow_chat)) { press(id, "always", null) }; add(context.getString(R.string.allow_once), true) { press(id, "once", null) } }
            "question" -> {
                val options = ask?.optJSONArray("options") ?: JSONArray()
                for (i in 0 until options.length()) {
                    val o = options.getJSONObject(i)
                    add(o.getString("label").take(16)) { press(id, "answer", o.getString("value")) }
                }
                if (options.length() == 0) add(context.getString(R.string.close)) { close(t) }
            }
            "running" -> { add(context.getString(R.string.hide)) { close(t) }; add(context.getString(R.string.stop)) { press(id, "stop", null) } }
            else -> add(context.getString(R.string.close)) { close(t) }
        }
        addView(row, LayoutParams(MATCH_PARENT, WRAP_CONTENT))
        visibility = VISIBLE
        onShow(true)
    }

    private fun close(t: JSONObject) {
        closed += mark(t)
        render()
    }

    private fun label(value: String, size: Float, tint: Int) = TextView(context).apply {
        text = value
        textSize = size
        setTextColor(tint)
    }

    private fun button(value: String, strong: Boolean, action: () -> Unit) = Button(context).apply {
        filterTouchesWhenObscured = true
        text = value
        isAllCaps = false
        textSize = 17f
        minHeight = (52 * d).toInt()
        backgroundTintList = ColorStateList.valueOf(if (strong) Color.rgb(62, 214, 120) else Color.rgb(58, 56, 70))
        setTextColor(if (strong) Color.BLACK else Color.WHITE)
        setOnClickListener {
            isEnabled = false
            action()
        }
    }
}
