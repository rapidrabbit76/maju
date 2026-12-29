package dev.yslee.maju

import android.app.Activity
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.view.View.MeasureSpec.EXACTLY
import android.view.View.MeasureSpec.UNSPECIFIED
import android.view.View.MeasureSpec.makeMeasureSpec
import java.io.File
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [34], qualifiers = "ko-w851dp-h393dp-land-440dpi")
class FaceTest {
    private val activity = Robolectric.buildActivity(Activity::class.java).setup().get()

    private fun save(name: String, image: Bitmap) = System.getenv("SCREENS")?.let { File(it, "$name.png").outputStream().use { o -> image.compress(Bitmap.CompressFormat.PNG, 100, o) } }

    @Test
    fun drawsMadeFacesInEveryMood() {
        val bear = """{"color":"#ffd34f","dark":"#17161d","wide":1.0,"tall":1.0,"corner":0.5,"gap":1.2,"tilt":0.1,"pupil":0.55,"shine":true,"cheeks":true,"brow":"soft","mouth":"cat"}"""
        val robot = """{"color":"#59e3ff","dark":"#ff4060","wide":1.3,"tall":0.6,"corner":0.12,"gap":1.0,"tilt":-0.1,"pupil":0.4,"shine":false,"cheeks":false,"brow":"bold","mouth":"flat"}"""
        for ((name, code) in listOf("bear" to bear, "robot" to robot)) for (mood in listOf("neutral", "happy", "angry", "love")) {
            val face = FaceView(activity)
            face.posing = true
            face.wear(JSONObject(code))
            face.online = true
            face.flash(mood, 60_000)
            face.measure(makeMeasureSpec(1170, EXACTLY), makeMeasureSpec(540, EXACTLY))
            face.layout(0, 0, 1170, 540)
            val image = Bitmap.createBitmap(1170, 540, Bitmap.Config.ARGB_8888)
            repeat(40) {
                org.robolectric.shadows.ShadowSystemClock.advanceBy(java.time.Duration.ofMillis(33))
                face.draw(Canvas(image).apply { drawColor(Color.BLACK) })
            }
            save("face_${name}_$mood", image)
            assertTrue((0 until 1170 step 9).any { x -> (0 until 540 step 9).any { y -> image.getPixel(x, y) != Color.BLACK } })
        }
    }

    @Test
    fun drawsTheBoard() {
        val strip = BoardStrip(activity) {}
        strip.show(JSONArray("""[{"project":"blog","state":"wait","ago":5},{"project":"a-very-long-project-name","state":"work","ago":700},{"project":"api","state":"done","ago":60},{"project":"x","state":"failed","ago":1}]"""))
        strip.measure(makeMeasureSpec(0, UNSPECIFIED), makeMeasureSpec(0, UNSPECIFIED))
        strip.layout(0, 0, strip.measuredWidth, strip.measuredHeight)
        val image = Bitmap.createBitmap(strip.width, strip.height, Bitmap.Config.ARGB_8888)
        strip.draw(Canvas(image).apply { drawColor(Color.BLACK) })
        save("strip", image)
        assertTrue(strip.filled && strip.childCount == 4)
        var gone = 0
        strip.drop = { gone = it }
        strip.show(JSONArray("""[{"project":"커피는 디카페인만 마신다","state":"memo","ago":0,"id":7}]"""))
        strip.measure(makeMeasureSpec(0, UNSPECIFIED), makeMeasureSpec(0, UNSPECIFIED))
        strip.layout(0, 0, strip.measuredWidth, strip.measuredHeight)
        save("memo", Bitmap.createBitmap(strip.width, strip.height, Bitmap.Config.ARGB_8888).also { strip.draw(Canvas(it).apply { drawColor(Color.BLACK) }) })
        strip.getChildAt(0).performClick()
        assertTrue(gone == 7)
    }

    private fun shot(face: FaceView, name: String, w: Int = 1170, h: Int = 540, frames: Int = 40): Bitmap {
        face.posing = true
        face.online = true
        face.measure(makeMeasureSpec(w, EXACTLY), makeMeasureSpec(h, EXACTLY))
        face.layout(0, 0, w, h)
        val image = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
        repeat(frames) {
            org.robolectric.shadows.ShadowSystemClock.advanceBy(java.time.Duration.ofMillis(33))
            face.draw(Canvas(image).apply { drawColor(Color.BLACK) })
        }
        save(name, image)
        return image
    }

    @Test
    fun dotsReachEveryEdge() {
        for ((name, w, h) in listOf(Triple("land", 1170, 540), Triple("port", 540, 1170))) {
            val face = FaceView(activity).apply { style = "dot" }
            val image = shot(face, "dot_$name", w, h)
            for ((x, y) in listOf(0 to 0, w - 30 to 0, 0 to h - 30, w - 30 to h - 30)) {
                assertTrue("$name $x $y", (x until x + 30).any { a -> (y until y + 30).any { b -> image.getPixel(a, b) != Color.BLACK } })
            }
            face.say("자막이 나와도 판은 그대로 있어야 해요. 두 줄까지 늘어나도 괜찮은지 봐요.", true, true)
            shot(face, "dot_${name}_say", w, h, 90)
        }
    }

    private fun fullFace(): FaceView {
        val frame = Bitmap.createBitmap(1170, 540, Bitmap.Config.ARGB_8888)
        frame.eraseColor(Color.DKGRAY)
        Canvas(frame).drawRect(500f, 200f, 670f, 230f, android.graphics.Paint().apply { color = Color.GREEN })
        val pack = JSONObject("""{"kind":"full","fit":"contain","back":"#000000","tint":"#ffffff","moods":{"neutral":{"image":["frame"]}}}""")
        return FaceView(activity).apply { wear(PackFace(pack, mapOf("frame" to frame))) }
    }

    @Test
    fun subtitlesKeepTheFullFaceInPlace() {
        val face = fullFace()
        fun markerY(image: Bitmap) = (0 until image.height).first { image.getPixel(585, it) == Color.GREEN }

        val idle = shot(face, "idle")
        face.say("안녕하세요", true, true)
        val caption = shot(face, "caption")
        assertTrue(Color.red(caption.getPixel(10, 530)) < Color.red(idle.getPixel(10, 530)))
        assertEquals(markerY(idle), markerY(caption))
        face.heard("자막이 두 줄로 늘어날 때도 얼굴은 제자리에 있어야 해요.")
        assertEquals(markerY(idle), markerY(shot(face, "heard")))
        org.robolectric.shadows.ShadowSystemClock.advanceBy(java.time.Duration.ofSeconds(6))
        assertTrue(idle.sameAs(shot(face, "after")))
    }

    @Test
    fun hiddenSubtitlesStillPlayLetterSounds() {
        val face = fullFace()
        val idle = shot(face, "no_text")
        val letters = mutableListOf<Char>()
        face.onLetter = { c, _ -> letters.add(c) }
        face.subtitles = false
        face.say("안녕!", true, true)
        assertTrue(idle.sameAs(shot(face, "no_reply")))
        assertTrue('!' in letters)
        face.heard("질문")
        assertTrue(idle.sameAs(shot(face, "no_question")))
        face.subtitles = true
        face.subtitleBackground = Color.BLUE
        assertEquals(Color.BLUE, shot(face, "blue_caption").getPixel(10, 530))
        face.subtitleBackground = Color.TRANSPARENT
        val transparent = shot(face, "clear_caption")
        assertEquals(Color.DKGRAY, transparent.getPixel(10, 530))
        assertTrue(!idle.sameAs(transparent))
    }

    /** 서버가 다듬은 견본. PACKS가 있을 때만 그려 본다. */
    @Test
    fun wearsPictureFaces() {
        val folder = System.getenv("PACKS") ?: return
        for (kind in listOf("eyes", "full")) {
            for (mood in listOf("neutral", "happy", "sad", "angry", "love", "asleep", "talk", "port")) {
                val face = FaceView(activity)
                face.wear(File(folder, "$kind.zip").inputStream().use { PackFace.read(it) })
                when (mood) {
                    "asleep" -> face.asleep = true
                    "talk" -> face.say("안녕하세요, 새 얼굴이에요.", true, false)
                    "port" -> Unit
                    else -> face.flash(mood, 60_000)
                }
                val image = if (mood == "port") shot(face, "pack_${kind}_$mood", 540, 1170) else shot(face, "pack_${kind}_$mood")
                assertTrue("$kind $mood", (0 until image.width step 9).any { x -> (0 until image.height step 9).any { y -> image.getPixel(x, y).let { Color.red(it) + Color.green(it) > 200 } } })
            }
        }
    }
}
