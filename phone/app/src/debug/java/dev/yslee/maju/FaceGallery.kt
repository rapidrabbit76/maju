package dev.yslee.maju

import android.app.Activity
import android.content.Intent
import android.content.pm.ActivityInfo
import android.graphics.Bitmap
import android.graphics.Rect
import android.os.Bundle
import android.os.Debug
import android.os.Handler
import android.os.HandlerThread
import android.os.Looper
import android.util.Log
import android.view.FrameMetrics
import android.view.PixelCopy
import android.view.View
import android.view.Window
import android.view.WindowManager
import java.io.File
import java.util.concurrent.CountDownLatch
import kotlin.concurrent.thread

/**
 * 얼굴만 띄워 보는 시험 화면.
 * adb shell am start -n <앱>/dev.yslee.maju.FaceGallery --es run moods --ez tall true
 * 찍은 그림은 앱의 files/shots에 남고, 끝나면 로그에 GALLERY done이 찍힌다.
 */
class FaceGallery : Activity() {
    private val main = Handler(Looper.getMainLooper())
    private val copier = HandlerThread("copy").apply { start() }
    private lateinit var face: FaceView
    @Volatile private var turn = 0

    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        face = FaceView(this)
        setContentView(face)
        onNewIntent(intent)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        val tall = intent.getBooleanExtra("tall", false)
        requestedOrientation = if (tall) ActivityInfo.SCREEN_ORIENTATION_PORTRAIT else ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE
        val mine = ++turn
        val run = intent.getStringExtra("run") ?: "show"
        thread {
            Thread.sleep(1500)
            val dir = File(filesDir, "shots/${if (tall) "tall" else "wide"}").apply { mkdirs() }
            face.posing = run == "moods"
            val only = intent.getStringExtra("styles")?.split(",") ?: FaceView.STYLES
            when (run) {
                "show" -> ui {
                    face.online = true
                    face.style = intent.getStringExtra("style") ?: "round"
                    intent.getStringExtra("mood")?.let(face::mood)
                    intent.getStringExtra("play")?.let(face::play)
                    intent.getStringExtra("say")?.let { face.say(it, true, true) }
                    face.hot = intent.getBooleanExtra("hot", false)
                    face.asleep = intent.getBooleanExtra("asleep", false)
                    face.aside = intent.getBooleanExtra("aside", false)
                }
                "moods" -> for (style in only) for (mood in FaceView.MOODS + "asleep") {
                    if (turn != mine) return@thread
                    ui {
                        reset(style)
                        when (mood) {
                            "hot" -> face.hot = true
                            "asleep" -> face.asleep = true
                            else -> face.flash(mood, 4000)
                        }
                    }
                    Thread.sleep(620)
                    shot(File(dir, "mood_${style}_$mood.png"), 4)
                }
                "motions" -> for (style in only) for (motion in FaceView.MOTIONS) {
                    if (turn != mine) return@thread
                    ui { reset(style) }
                    Thread.sleep(350)
                    val long = FACE_MOTIONS.getValue(motion)
                    val began = System.currentTimeMillis()
                    ui { face.play(motion) }
                    for (i in 0..7) {
                        val wait = began + long * (i * 2 + 1) / 16 - System.currentTimeMillis()
                        if (wait > 0) Thread.sleep(wait)
                        shot(File(dir, "motion_${style}_${motion}_$i.png"), 6)
                    }
                    Thread.sleep(200)
                }
                "extras" -> for ((name, wait, act) in scenes()) {
                    if (turn != mine) return@thread
                    ui {
                        reset(only.first())
                        act()
                    }
                    Thread.sleep(wait)
                    shot(File(dir, "extra_$name.png"), 3)
                }
            }
            if (run == "bench") bench(only)
            if (run == "overlap") overlap(only)
            if (run == "idle") idle()
            if (run == "turn") for (paged in listOf(false, true)) {
                ui {
                    requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE
                    reset(only.first())
                    if (paged) scenes().first { it.first == "page_long" }.third() else face.say("화면이 돌아가는 중이야. 어지럽지 않지?", true, true)
                }
                Thread.sleep(2500)
                ui { requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_PORTRAIT }
                while (face.width > face.height) Thread.sleep(2)
                for (i in 0..7) {
                    shot(File(dir, "turn_${paged}_$i.png"), 4)
                    Thread.sleep(40)
                }
            }
            Log.i("GALLERY", "done $run")
        }
    }

    private fun peek(name: String) = FaceView::class.java.getDeclaredField(name).run { isAccessible = true; get(face) }

    /** 자막과 눈 사이의 띠가 늘 비어 있는지 화면 점을 세어 본다. */
    private fun overlap(only: List<String>) {
        val long = "블로그 테스트를 돌려 봤는데 스물네 개 가운데 두 개가 실패했어. 하나는 날짜 형식이 달라서 그렇고, 다른 하나는 이미지 주소가 바뀌어서 그래. 둘 다 금방 고칠 수 있을 것 같은데, 내가 바로 고쳐서 다시 돌려 볼까?"
        var bad = 0
        var all = 0
        for (style in only) for (mood in listOf("neutral", "surprised", "excited", "love", "cry", "hot", "shy")) for (aside in listOf(false, true)) for (text in listOf("안녕!", long)) {
            ui {
                reset(style)
                face.aside = aside
                if (mood == "hot") face.hot = true else face.flash(mood, 5000)
                face.say(text, true, true)
            }
            for (n in 0..5) {
                ui { face.look(0f, 1f) }
                Thread.sleep(150)
            }
            var top = 0f
            ui { top = peek("zone") as Float }
            val d = resources.displayMetrics.density
            val area = Rect(0, top.toInt() + 1, if (aside && face.width > face.height) face.width / 2 else face.width, (top + 11 * d).toInt())
            val image = Bitmap.createBitmap(area.width(), area.height(), Bitmap.Config.ARGB_8888)
            val done = CountDownLatch(1)
            PixelCopy.request(window, area, image, { done.countDown() }, Handler(copier.looper))
            done.await()
            val dots = IntArray(image.width * image.height)
            image.getPixels(dots, 0, image.width, 0, 0, image.width, image.height)
            val lit = dots.count { it and 0xffffff != 0 }
            all++
            if (lit > 0) {
                bad++
                Log.i("BENCH", "overlap $style $mood aside=$aside long=${text === long} lit=$lit")
            }
        }
        Log.i("BENCH", "overlap checked $all bad $bad")
    }

    /** 가만히 둘 때 하는 눈짓의 간격을 적는다. */
    private fun idle() {
        for (state in listOf("idle", "asleep", "say", "hearing")) {
            ui {
                reset("round")
                face.asleep = state == "asleep"
                if (state == "say") face.say("가나다라 ".repeat(300), true, true)
                if (state == "hearing") face.hearing(true, .3f)
            }
            val seen = ArrayList<String>()
            var last = ""
            val began = System.currentTimeMillis()
            var at = began
            while (System.currentTimeMillis() - began < if (state == "idle") 150_000 else 32_000) {
                val now = peek("motion") as String
                if (now != last && now.isNotEmpty()) {
                    seen += "$now+${(System.currentTimeMillis() - at) / 1000}s"
                    at = System.currentTimeMillis()
                }
                last = now
                Thread.sleep(40)
            }
            Log.i("BENCH", "motions while $state: $seen")
        }
    }

    /** 한 장면을 4초씩 두고 프레임 시간과, 따로 새로 만든 객체 양을 잰다. */
    private fun bench(only: List<String>) {
        val cases = listOf("neutral" to {}, "gaze" to {}, "love" to { face.flash("love", 20_000) }, "excited" to { face.flash("excited", 20_000) },
            "dizzy" to { face.flash("dizzy", 20_000) }, "hot" to { face.hot = true }, "asleep" to { face.asleep = true },
            "say" to { face.say("오늘은 낮에 조금 따뜻하고 저녁부터 비가 와. 나갈 때 우산 꼭 챙겨! ".repeat(3), true, true) },
            "page" to { face.page("라면 맛있게 끓이기", List(16) { "${it % 9 + 1}. 면과 분말 스프, 건더기 스프를 함께 넣는다" }, 30) },
            "card" to { face.card("서울 날씨", "23°", listOf("맑음, 바람 약함", "최고 26° 최저 17°"), 30) })
        for (style in only) for ((name, act) in if (style == only.first()) cases else cases.take(6)) {
            val spent = ArrayList<Long>(600)
            val drawn = ArrayList<Long>(600)
            val listen = Window.OnFrameMetricsAvailableListener { _, m, _ ->
                spent += m.getMetric(FrameMetrics.TOTAL_DURATION)
                drawn += m.getMetric(FrameMetrics.DRAW_DURATION)
            }
            var gaze = name == "gaze"
            ui { reset(style); act() }
            if (gaze) thread { var n = 0; while (gaze) { val x = kotlin.math.sin(n++ / 9f); main.post { face.look(x, x / 2) }; Thread.sleep(33) } }
            Thread.sleep(1200)
            ui { window.addOnFrameMetricsAvailableListener(listen, Handler(copier.looper)) }
            Thread.sleep(4000)
            ui { window.removeOnFrameMetricsAvailableListener(listen) }
            Thread.sleep(200)
            val before = stat("art.gc.bytes-allocated")
            val gcs = stat("art.gc.gc-count")
            Thread.sleep(4000)
            val made = stat("art.gc.bytes-allocated") - before
            gaze = false
            spent.sort()
            drawn.sort()
            Log.i("BENCH", "%-6s %-8s fps %5.1f  total p50 %5.1f p95 %5.1f ms  draw p50 %5.2f p95 %5.2f ms  alloc %5d KB/s  gc %d".format(style, name,
                spent.size / 4f, spent[spent.size / 2] / 1e6, spent[spent.size * 95 / 100] / 1e6, drawn[drawn.size / 2] / 1e6,
                drawn[drawn.size * 95 / 100] / 1e6, made / 4096, stat("art.gc.gc-count") - gcs))
        }
    }

    private fun stat(name: String) = Debug.getRuntimeStat(name).toLong()

    private fun reset(style: String) {
        face.dismiss()
        face.online = true
        face.note = ""
        face.awaiting = false
        face.style = style
        face.hot = false
        face.asleep = false
        face.aside = false
        face.flash("neutral", 1)
        face.mood("neutral")
        face.hearing(true, 0f)
        face.hearing(false, 0f)
        face.heard(" ")
        face.hearing(true, 0f)
        face.hearing(false, 0f)
        face.look(0f, 0f)
        face.subtitleSize = 28f
    }

    private fun scenes(): List<Triple<String, Long, () -> Unit>> {
        val recipe = listOf("1. 물 550 ml를 끓인다", "2. 면과 분말 스프, 건더기 스프를 함께 넣는다", "3. 중간 불에서 4분 더 끓인다",
            "4. 달걀은 마지막 1분에 넣고 젓지 않는다", "5. 파를 송송 썰어 올린다", "6. 불을 끄고 1분 뜸을 들인다",
            "- 매운맛을 줄이려면 우유를 두 숟갈 넣어요", "- 치즈는 불을 끈 뒤에 올려요")
        return listOf(
            Triple("say_short", 1600L) { face.say("안녕, 나 마주야!", true, true) },
            Triple("say_mid", 4200L) { face.say("오늘은 낮에 조금 따뜻하고 저녁부터 비가 와. 나갈 때 우산 꼭 챙겨!", true, true); face.flash("happy", 9000) },
            Triple("say_long", 9000L) { face.say("블로그 테스트를 돌려 봤는데 스물네 개 가운데 두 개가 실패했어. 하나는 날짜 형식이 달라서 그렇고, 다른 하나는 이미지 주소가 바뀌어서 그래. 둘 다 금방 고칠 수 있을 것 같은데, 내가 바로 고쳐서 다시 돌려 볼까?", true, true) },
            Triple("say_aside", 4200L) { face.aside = true; face.say("작업 내용을 확인하고 시작을 눌러 줘. 나는 옆에서 기다릴게.", true, true) },
            Triple("aside", 900L) { face.aside = true },
            Triple("heard", 700L) { face.heard("마주야 내일 아침 날씨 어때") },
            Triple("hearing", 700L) { face.hearing(true, .7f) },
            Triple("offline", 700L) { face.online = false },
            Triple("say_surprised", 3000L) { face.say("우와, 깜짝이야! 진짜로 그런 일이 있었어?", true, true); face.flash("surprised", 9000) },
            Triple("say_hot", 3000L) { face.hot = true; face.say("모터가 너무 뜨거워. 잠깐만 쉴게…", true, true) },
            Triple("card_lines", 900L) { face.card("서울 날씨", "23°", listOf("맑음, 바람 약함", "최고 26° 최저 17°", "저녁 7시부터 비 소식이 있어요"), 20) },
            Triple("card_alone", 900L) { face.card("지금 시각", "12:34", listOf(), 20) },
            Triple("card_words", 900L) { face.card("다음 일정", "월요일 오후 3시", listOf("치과 예약", "강남역 3번 출구 앞"), 20) },
            Triple("card_say", 3500L) { face.card("타이머", "끝!", listOf("라면"), 20); face.say("면이 다 익었어. 얼른 불 꺼!", true, true) },
            Triple("card_aside", 900L) { face.aside = true; face.card("서울 날씨", "23°", listOf("맑음, 바람 약함", "최고 26° 최저 17°"), 20) },
            Triple("page_short", 900L) { face.page("라면 맛있게 끓이기", recipe.take(4), 20) },
            Triple("page_long", 900L) { face.page("라면 맛있게 끓이기", recipe + recipe, 26) },
            Triple("page_mid", 13000L) { face.page("블로그 작업 끝", recipe + recipe, 26) },
            Triple("page_end", 22000L) { face.page("블로그 작업 끝", recipe + recipe, 26) },
            Triple("page_say", 3500L) { face.page("라면 맛있게 끓이기", recipe + recipe, 26); face.say("천천히 읽어 봐. 다 보면 두드려 줘.", true, true) })
    }

    private fun ui(work: () -> Unit) {
        val done = CountDownLatch(1)
        main.post {
            work()
            done.countDown()
        }
        done.await()
    }

    private fun shot(file: File, shrink: Int) {
        val image = Bitmap.createBitmap(face.width / shrink, face.height / shrink, Bitmap.Config.ARGB_8888)
        val done = CountDownLatch(1)
        PixelCopy.request(window, image, { done.countDown() }, Handler(copier.looper))
        done.await()
        file.outputStream().use { image.compress(Bitmap.CompressFormat.PNG, 100, it) }
    }

    override fun onWindowFocusChanged(focus: Boolean) {
        super.onWindowFocusChanged(focus)
        @Suppress("DEPRECATION")
        window.decorView.systemUiVisibility = View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY or View.SYSTEM_UI_FLAG_FULLSCREEN or
            View.SYSTEM_UI_FLAG_HIDE_NAVIGATION or View.SYSTEM_UI_FLAG_LAYOUT_STABLE or
            View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN or View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
    }
}
