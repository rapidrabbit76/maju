package dev.yslee.maju

import android.Manifest.permission.CAMERA
import android.Manifest.permission.RECORD_AUDIO
import android.content.Intent
import android.content.pm.ActivityInfo
import android.content.pm.PackageManager.PERMISSION_GRANTED
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.Point
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.ViewConfiguration
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.view.WindowManager
import android.widget.Button
import android.widget.FrameLayout
import android.widget.TextView
import androidx.activity.ComponentActivity
import androidx.activity.result.contract.ActivityResultContracts.RequestMultiplePermissions
import androidx.lifecycle.Lifecycle
import kotlin.math.abs
import kotlin.math.hypot
import org.json.JSONArray
import org.json.JSONObject

internal fun Intent.takePairingToken(packageName: String): String? {
    val pairing = component?.packageName == packageName && component?.className == "$packageName.MainActivity" &&
        flags and Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY == 0
    val token = if (pairing) getStringExtra("token") else null
    removeExtra("token")
    return token?.takeIf { it.matches(Regex("[0-9a-f]{32}")) }
}

class MainActivity : ComponentActivity() {
    private val main = Handler(Looper.getMainLooper())
    private lateinit var face: FaceView
    private lateinit var panel: TaskPanel
    private lateinit var board: ScreenPanel
    private lateinit var strip: BoardStrip
    private lateinit var air: Air
    private lateinit var standButton: Button
    private lateinit var link: Link
    private lateinit var monitoring: TextView
    private val space = SpaceMonitor(SystemClock::elapsedRealtime) { link.send(it.json()) }
    private lateinit var ear: Ear
    private val voice = Voice()
    /** 끼어든 소리가 사람 말이 아니었으면 하던 말을 잇는다. */
    private val goOn: Runnable = Runnable {
        main.removeCallbacks(goOn)
        voice.resume()
    }
    private lateinit var senses: Senses
    private lateinit var updater: Updater
    private lateinit var updateButton: Button
    private var portrait = false
    private var fresh = false
    private var notice = ""
    private var bodyNote = ""
    private var sight: Sight? = null
    private var touch = true
    private var sharp = false
    private var tasks: Set<String>? = null
    private var body = "resting"
    private var smiledAt = 0L
    private val gaze = Gaze()
    private val wardrobe by lazy { Wardrobe(this) { main.post { face.wear(it) } } }
    private var asking = false
    private val photo = PhotoRequest({ done ->
        if (hasWindowFocus()) sight?.shoot(done) ?: done(null) else done(null)
    }, { data ->
        face.dismiss()
        if (link.online) {
            voice.cue(if (data.isEmpty()) "sad" else "heard")
            link.large("photo", data)
        }
    })
    private var pressedLong = false
    private var cancelledPhoto = false
    private var downX = 0f
    private var downY = 0f
    private val rest = Runnable {
        pressedLong = true
        layDown()
    }

    private val ask = registerForActivityResult(RequestMultiplePermissions()) { begin() }
    private val listen = Runnable { if (link.online) ear.listen() }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        val d = resources.displayMetrics.density
        face = FaceView(this)
        updater = Updater(this) { main.post { notice = it; tellNote() } }.also { it.open() }
        window.attributes = window.attributes.apply { rotationAnimation = WindowManager.LayoutParams.ROTATION_ANIMATION_JUMPCUT }
        @Suppress("DEPRECATION")
        val version = packageManager.getPackageInfo(packageName, 0).longVersionCode
        air = Air(this)
        link = Link(version, air, ::receive, voice::speech) { online ->
            face.online = online
            if (!online) {
                space.disconnect()
                monitoring.visibility = View.GONE
                photo.cancel()
                sight?.close()
                sight = null
                fresh = false
                main.removeCallbacks(listen)
                main.removeCallbacks(goOn)
                ear.stop()
                voice.hush()
                face.awaiting = false
                board.show(null)
                strip.show(JSONArray())
                panel.show(JSONArray())
                face.dismiss()
                body = "resting"
            } else begin()
            arrange()
        }
        panel = TaskPanel(this, { id, button, choice -> link.send("press", "id" to id, "button" to button, "choice" to choice) }) {
            asking = it
            arrange()
        }
        board = ScreenPanel(this, { key, label -> link.send("screen_press", "key" to key, "label" to label) }) { link.send("screen_close", "key" to it) }
        strip = BoardStrip(this) { link.send("board_clear") }
        strip.drop = { link.send("memo_drop", "id" to it) }
        ear = Ear(link, { on, level -> face.hearing(on, level) }) { feel("loud") }
        ear.muted = { voice.speaking }
        ear.played = { voice.played }
        ear.gazed = { ms -> gaze.since(SystemClock.elapsedRealtime() - ms) }
        ear.onBarge = {
            voice.hold()
            main.removeCallbacks(goOn)
            main.postDelayed(goOn, 16_000)
        }
        ear.onQuiet = { goOn.run() }
        face.onLetter = voice::letter
        face.onPageEnd = { link.send("closed") }
        senses = Senses(this, link, { (sight?.fps ?: 0f) to (sight?.cost ?: 0f) }, ::feel)
        senses.onTurn = ::turn
        senses.onProximity = space::proximity
        monitoring = TextView(this).apply {
            setText(R.string.space_monitor)
            setTextColor(Color.WHITE)
            setBackgroundColor(0xDF064A52.toInt())
            val pad = (6 * d).toInt()
            setPadding(2 * pad, pad, 2 * pad, pad)
            visibility = View.GONE
        }
        updateButton = Button(this).apply {
            filterTouchesWhenObscured = true
            text = getString(R.string.update)
            isAllCaps = false
            textSize = 17f
            backgroundTintList = ColorStateList.valueOf(Color.rgb(62, 214, 120))
            setTextColor(Color.BLACK)
            visibility = View.GONE
            setOnClickListener { updater.install(link.token, link.base, link.client) }
        }
        standButton = Button(this).apply {
            filterTouchesWhenObscured = true
            text = getString(R.string.stand)
            isAllCaps = false
            textSize = 17f
            backgroundTintList = ColorStateList.valueOf(Color.rgb(94, 67, 183))
            setTextColor(Color.WHITE)
            visibility = View.GONE
            setOnClickListener { link.send("stand") }
        }
        setContentView(FrameLayout(this).apply {
            setBackgroundColor(Color.BLACK)
            isForceDarkAllowed = false
            addView(face, MATCH_PARENT, MATCH_PARENT)
            addView(standButton, FrameLayout.LayoutParams((120 * d).toInt(), (56 * d).toInt(), Gravity.TOP or Gravity.END).apply {
                setMargins(0, (12 * d).toInt(), (20 * d).toInt(), 0)
            })
            addView(updateButton, FrameLayout.LayoutParams((160 * d).toInt(), (56 * d).toInt(), Gravity.TOP or Gravity.START).apply {
                setMargins((36 * d).toInt(), (44 * d).toInt(), 0, 0)
            })
            addView(strip, stripPlace())
            addView(board, panelPlace(true))
            addView(panel, panelPlace(false))
            addView(monitoring, FrameLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT, Gravity.TOP or Gravity.START).apply {
                setMargins((36 * d).toInt(), (8 * d).toInt(), 0, 0)
            })
        })
        face.setOnTouchListener(Touch())
        if (savedInstanceState == null) pair(intent) else intent.removeExtra("token")
        val need = arrayOf(CAMERA, RECORD_AUDIO)
        if (need.any { checkSelfPermission(it) != PERMISSION_GRANTED }) ask.launch(need)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        pair(intent)
        if (lifecycle.currentState.isAtLeast(Lifecycle.State.STARTED)) connect()
    }

    private fun pair(from: Intent) {
        val token = from.takePairingToken(packageName) ?: return
        val store = getSharedPreferences("link", MODE_PRIVATE)
        if (token == store.getString("token", null)) return
        air.forget()
        store.edit().putString("token", token).apply()
    }

    private fun connect() {
        link.start(getSharedPreferences("link", MODE_PRIVATE).getString("token", "")!!)
    }

    override fun onDestroy() {
        updater.close()
        super.onDestroy()
    }

    /** 모터가 폰을 돌리면 화면도 따라 돈다. 어느 쪽인지는 폰이 중력으로 스스로 안다. */
    private fun turn(upright: Boolean) {
        portrait = upright
        requestedOrientation = if (upright) ActivityInfo.SCREEN_ORIENTATION_PORTRAIT else ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE
        sight?.portrait = upright
        panel.layoutParams = panelPlace(false)
        board.layoutParams = panelPlace(true)
        strip.portrait = upright
        strip.layoutParams = stripPlace()
    }

    /** 허락을 묻는 카드가 에이전트 화면보다 먼저다. */
    private fun arrange() {
        val open = board.filled && !asking && link.online
        board.visibility = if (open) View.VISIBLE else View.GONE
        strip.visibility = if (strip.filled && !open && !asking && link.online) View.VISIBLE else View.GONE
        face.slim = open
        face.aside = asking || open
        refresh()
    }

    private fun over(v: View, e: MotionEvent) = v.visibility == View.VISIBLE && e.x >= v.left && e.x < v.right && e.y >= v.top && e.y < v.bottom

    /** 카드 위를 눌러도 2초면 눕는다. 얼굴 위는 Touch가 맡는다. */
    override fun dispatchTouchEvent(e: MotionEvent): Boolean {
        when (e.actionMasked) {
            MotionEvent.ACTION_DOWN -> {
                cancelledPhoto = photo.active
                if (cancelledPhoto) photo.cancel()
                pressedLong = false
                downX = e.x
                downY = e.y
                if (cancelledPhoto || over(panel, e) || over(board, e)) main.postDelayed(rest, 2000)
            }
            MotionEvent.ACTION_MOVE -> if (hypot(e.x - downX, e.y - downY) > ViewConfiguration.get(this).scaledTouchSlop) main.removeCallbacks(rest)
            MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> {
                main.removeCallbacks(rest)
                if (pressedLong) e.action = MotionEvent.ACTION_CANCEL
            }
        }
        return cancelledPhoto || super.dispatchTouchEvent(e)
    }

    private fun stripPlace() = FrameLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT, Gravity.TOP or Gravity.CENTER_HORIZONTAL).apply {
        topMargin = ((if (portrait) 44 else 12) * resources.displayMetrics.density).toInt()
    }

    private fun requestPhoto() {
        if (photo.active) return
        if (sight == null || !hasWindowFocus() || !lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED)) {
            return link.large("photo", "")
        }
        face.card(getString(R.string.photo), "1", listOf(getString(R.string.photo_hint)), 2)
        voice.cue("task")
        photo.start()
    }

    private fun layDown() {
        link.send("lie")
        face.flash("sad", 1500)
        voice.cue("sad")
    }

    private fun panelPlace(big: Boolean): FrameLayout.LayoutParams {
        val size = Point().also { @Suppress("DEPRECATION") windowManager.defaultDisplay.getRealSize(it) }
        val long = maxOf(size.x, size.y)
        val m = (14 * resources.displayMetrics.density).toInt()
        return (if (portrait) FrameLayout.LayoutParams(MATCH_PARENT, long * (if (big) 61 else 43) / 100, Gravity.BOTTOM)
        else FrameLayout.LayoutParams(long * (if (big) 58 else 46) / 100, MATCH_PARENT, Gravity.END)).apply { setMargins(m, m, m, m) }
    }

    private fun tellNote() {
        face.note = when {
            sight == null -> getString(R.string.need_camera)
            !ear.allowed -> getString(R.string.need_mic)
            else -> notice.ifEmpty { bodyNote }
        }
    }

    private fun begin() {
        if (!link.online) return
        ear.allowed = checkSelfPermission(RECORD_AUDIO) == PERMISSION_GRANTED
        face.awaiting = ear.auto && ear.allowed
        if (sight == null && checkSelfPermission(CAMERA) == PERMISSION_GRANTED) {
            val camera = Sight(this, space, ::saw)
            sight = camera
            camera.sharp = sharp
            camera.portrait = portrait
            camera.start {
                sight = null
                tellNote()
            }
        }
        tellNote()
    }

    override fun onStart() {
        super.onStart()
        senses.start()
        connect()
    }

    override fun onPause() {
        photo.cancel()
        super.onPause()
    }

    override fun onStop() {
        main.removeCallbacks(rest)
        senses.stop()
        link.stop()
        super.onStop()
    }

    override fun onWindowFocusChanged(focus: Boolean) {
        super.onWindowFocusChanged(focus)
        if (!focus) photo.cancel()
        @Suppress("DEPRECATION")
        if (focus) window.decorView.systemUiVisibility = View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY or View.SYSTEM_UI_FLAG_FULLSCREEN or
            View.SYSTEM_UI_FLAG_HIDE_NAVIGATION or View.SYSTEM_UI_FLAG_LAYOUT_STABLE or
            View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN or View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
    }

    /** 눈동자는 폰이 바로 움직이고, 고개는 Mac에 각도를 보내 맡긴다. */
    private fun saw(look: Look?, age: Long) {
        if (look == null) {
            link.send("face", "seen" to false)
            return
        }
        senses.faceAt = SystemClock.elapsedRealtime()
        gaze.add(senses.faceAt, look.facing && look.dist < 2f)
        link.send("face", "seen" to true, "yaw" to look.yaw, "pitch" to look.pitch, "dist" to look.dist, "age" to age,
            "facing" to look.facing, "eyes" to look.eyes, "smile" to look.smile, "count" to look.count)
        main.post {
            face.look(look.yaw / 28, -look.pitch / 22)
            val now = System.currentTimeMillis()
            if (look.smile > .85f && now - smiledAt > 12_000) {
                smiledAt = now
                face.flash("happy", 1800)
                link.send("feel", "what" to "smile")
            }
        }
    }

    private fun feel(what: String) {
        when (what) {
            "near" -> {
                face.flash("flinch", 450)
                voice.cue("flinch")
            }
            "bump", "loud" -> {
                face.flash("surprised", 900)
                voice.cue("surprised")
            }
            "pet" -> {
                face.flash("love", 2200)
                voice.cue("love")
            }
            "tilt" -> {
                face.flash("surprised", 1200)
                voice.cue("flinch")
            }
            "shaken" -> {
                face.flash("dizzy", 3000)
                voice.cue("surprised")
            }
            "dark" -> {
                face.asleep = true
                voice.cue("sleep")
            }
            "bright" -> {
                face.asleep = false
                face.flash("surprised", 700)
                voice.cue("wake")
            }
        }
        link.send("feel", "what" to what)
    }

    private fun refresh() {
        standButton.visibility = if (link.online && body == "resting" && !face.aside && !face.hot) View.VISIBLE else View.GONE
        updateButton.visibility = if (link.online && fresh && body == "resting") View.VISIBLE else View.GONE
    }

    private fun receive(m: JSONObject) {
        when (m.getString("t")) {
            "space_clock" -> SpaceClock.parse(m)?.let(space::echo)
            "space" -> {
                val on = m.opt("on") == true
                val scan = m.opt("scan") as? Int ?: 0
                space.configure(on, scan, manual = m.opt("manual") == true, split = m.opt("split") == true)
                space.proximity(senses.near)
                monitoring.setText(if (scan > 0) R.string.space_scan else R.string.space_monitor)
                monitoring.visibility = if (on) View.VISIBLE else View.GONE
            }
            "mood" -> face.mood(m.getString("name"))
            "eyes" -> face.play(m.getString("name"))
            "page" -> {
                photo.cancel()
                val lines = m.getJSONArray("lines")
                face.page(m.getString("title"), List(lines.length()) { lines.getString(it) }, m.getInt("seconds"))
                voice.cue("task")
            }
            "voice" -> {
                voice.begin()
                ear.attend()
            }
            "hush" -> {
                main.removeCallbacks(goOn)
                voice.hush()
                face.play("widen")
            }
            "go_on" -> goOn.run()
            "wake" -> {
                face.play("widen")
                voice.cue("listen")
                main.postDelayed(listen, 260)
            }
            "update" -> {
                fresh = true
                refresh()
            }
            "say" -> face.say(m.getString("text"), m.optBoolean("start"), m.optBoolean("end"))
            "heard" -> {
                face.heard(m.getString("text"))
                voice.cue(if (m.getString("text").isEmpty()) "sad" else "heard")
            }
            "card" -> {
                photo.cancel()
                val lines = m.getJSONArray("lines")
                face.card(m.getString("title"), m.getString("value"), List(lines.length()) { lines.getString(it) }, m.getInt("seconds"))
            }
            "tasks" -> {
                val list = m.getJSONArray("items")
                val now = List(list.length()) { list.getJSONObject(it).run { "${getInt("id")}${getString("state")}" } }.toSet()
                if (tasks != null && (now - tasks!!).any { !it.endsWith("running") && !it.endsWith("cancelled") }) voice.cue("task")
                tasks = now
                panel.show(list)
            }
            "photo" -> requestPhoto()
            "air" -> air.learn(m)
            "board" -> {
                strip.show(m.getJSONArray("items"))
                arrange()
            }
            "screen" -> {
                if (board.show(m.optJSONObject("item"))) voice.cue("task")
                arrange()
            }
            "body" -> {
                body = m.getString("state")
                senses.loose = body == "resting" || body == "absent"
                bodyNote = m.getString("note")
                face.hot = m.optBoolean("hot")
                tellNote()
                face.asleep = m.getBoolean("asleep")
                refresh()
            }
            "config" -> {
                val pack = m.optString("face").takeIf(::isFacePack)
                wardrobe.wanted = pack ?: ""
                if (pack == null) wardrobe.forget()
                if (pack != null) wardrobe.fetch(pack, link.token, link.base, link.client)
                else m.optJSONObject("mine")?.let(face::wear) ?: run { face.style = m.optString("face", "round") }
                face.subtitleSize = m.getDouble("subtitle_size").toFloat()
                face.subtitles = m.optBoolean("subtitles", true)
                val background = Color.parseColor(m.optString("subtitle_background", "#000000"))
                val alpha = (m.optInt("subtitle_opacity", 80).coerceIn(0, 100) * 255 + 50) / 100
                face.subtitleBackground = Color.argb(alpha, Color.red(background), Color.green(background), Color.blue(background))
                touch = m.getBoolean("touch")
                voice.volume = m.optDouble("beep", 50.0).toFloat() / 100
                voice.aloud = m.optString("voice", "beep") != "beep"
                voice.speechSpeed = (m.optDouble("speech_speed", 100.0) / 100).toFloat().coerceIn(.5f, 2f)
                ear.barge = m.optBoolean("barge")
                voice.speechVolume = m.optDouble("voice_volume", 80.0).toFloat() / 100
                sharp = m.optBoolean("sharp")
                sight?.sharp = sharp
                senses.proximity = m.getBoolean("proximity")
                senses.light = m.getBoolean("light")
                senses.darkLux = m.getDouble("dark_lux").toFloat()
                senses.motion = m.getBoolean("motion")
                ear.auto = m.getBoolean("auto_listen")
                face.awaiting = ear.auto && ear.allowed
                ear.startle = m.getDouble("startle").toFloat()
            }
        }
    }

    /** 두드리면 듣기, 문지르면 쓰다듬기, 2초 누르면 눕기. */
    private inner class Touch : View.OnTouchListener {
        private var x = 0f
        private var y = 0f
        private var path = 0f
        private var held = false
        private var petted = 0L
        private val slop = ViewConfiguration.get(this@MainActivity).scaledTouchSlop
        private val lie = Runnable {
            held = true
            layDown()
        }

        override fun onTouch(v: View, e: MotionEvent): Boolean {
            when (e.actionMasked) {
                MotionEvent.ACTION_DOWN -> {
                    x = e.x
                    y = e.y
                    path = 0f
                    held = false
                    main.postDelayed(lie, 2000)
                }
                MotionEvent.ACTION_MOVE -> {
                    path += hypot(e.x - x, e.y - y)
                    x = e.x
                    y = e.y
                    if (path > slop * 2) main.removeCallbacks(lie)
                    val now = System.currentTimeMillis()
                    if (touch && path > v.width * .35f && now - petted > 2500) {
                        petted = now
                        feel("pet")
                    }
                }
                MotionEvent.ACTION_UP -> {
                    main.removeCallbacks(lie)
                    if (!held && abs(path) <= slop * 2) {
                        v.performClick()
                        if (face.dismiss()) {
                            link.send("closed")
                            return true
                        }
                        if (ear.listening) {
                            ear.cancel()
                        } else if (link.online) {
                            voice.hush()
                            link.send("hush")
                            voice.cue("listen")
                        main.postDelayed(listen, 230)
                        }
                    }
                }
                MotionEvent.ACTION_CANCEL -> main.removeCallbacks(lie)
            }
            return true
        }
    }
}
