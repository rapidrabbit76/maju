package dev.yslee.maju

import android.app.Activity
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.view.View
import android.view.View.MeasureSpec.EXACTLY
import android.view.View.MeasureSpec.makeMeasureSpec
import android.view.ViewGroup
import android.widget.Button
import android.widget.TextView
import java.io.File
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

/** 폰 없이 에이전트 화면을 그려 본다. SCREENS에 폴더를 주면 그림을 남긴다. */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [34], qualifiers = "ko-w851dp-h393dp-land-440dpi")
class ScreenPanelTest {
    private val pressed = mutableListOf<String>()
    private val panel = ScreenPanel(Robolectric.buildActivity(Activity::class.java).setup().get(), { k, l -> pressed += "$k:$l" }) { pressed += "닫음:$it" }

    private fun all(v: View): List<View> = listOf(v) + if (v is ViewGroup) (0 until v.childCount).flatMap { all(v.getChildAt(it)) } else listOf()

    private fun draw(name: String, wide: Int, tall: Int): Bitmap {
        panel.visibility = View.VISIBLE
        panel.measure(makeMeasureSpec(wide, EXACTLY), makeMeasureSpec(tall, EXACTLY))
        panel.layout(0, 0, wide, tall)
        val image = Bitmap.createBitmap(wide, tall, Bitmap.Config.ARGB_8888)
        panel.draw(Canvas(image).apply { drawColor(Color.BLACK) })
        System.getenv("SCREENS")?.let { File(it, "$name.png").outputStream().use { o -> image.compress(Bitmap.CompressFormat.PNG, 100, o) } }
        return image
    }

    private val blocks = """{"type":"progress","value":68.0,"label":"이미지 올리는 중"},
        {"type":"table","rows":[["검사","결과","시간"],["테스트","128개 통과","12초"],["빌드","성공","42초"]]},
        {"type":"chart","style":"bar","values":[3,5,4,7,6,9,8],"labels":["월","화","수","목","금","토","일"],"label":"이번 주 방문"}"""
    private fun item(key: String, inside: String) = JSONObject("""{"key":"$key","by":"Claude Code","title":"블로그 배포 중","blocks":[$inside]}""")

    @Test
    fun drawsEveryBlockAndSendsTaps() {
        assertTrue(panel.show(item("a", """$blocks,{"type":"buttons","items":["멈추기","로그 보기"]}""")))
        draw("wide", 1330, 1000)
        draw("tall", 1000, 1400)
        val log = all(panel).filterIsInstance<Button>().first { it.text == "로그 보기" }
        assertTrue(log.filterTouchesWhenObscured)
        log.performClick()
        all(panel).first { it.contentDescription == "화면 닫기" }.performClick()
        assertEquals(listOf("a:로그 보기", "닫음:a"), pressed)
        assertFalse(panel.show(item("a", blocks)))
        assertTrue(panel.show(item("b", blocks)))
        assertFalse(panel.show(null))
        assertFalse(panel.filled)
    }

    @Test
    fun drawsNumbersListsAndLines() {
        panel.show(item("c", """{"type":"number","value":"1,284,000원","label":"이번 달 매출"},{"type":"chart","style":"line","values":[1.5,2.5,2,4,3.5],"labels":[],"label":""},
            {"type":"list","items":["운동화 끈 묶기","아주 길어서 한 줄에 다 들어가지 않는 할 일은 다음 줄로 이어져야 한다"]},{"type":"text","text":"끝"},
            {"type":"buttons","items":["첫째","둘째","셋째","넷째"]}"""))
        draw("mix", 1000, 1400)
        assertTrue(all(panel).filterIsInstance<TextView>().any { it.text == "1,284,000원" })
        panel.show(item("d", """{"type":"chart","style":"line","values":[2],"labels":["하나"],"label":""},{"type":"chart","style":"bar","values":[-3,0,2],"labels":[],"label":""},{"type":"hologram"}"""))
        draw("odd", 1330, 1000)
    }

    /** 소개 페이지에 쓰는 그림. */
    @Test
    @Config(sdk = [34], qualifiers = "en-w851dp-h393dp-land-440dpi")
    fun drawsTheScreenOnTheWebsite() {
        panel.show(JSONObject("""{"key":"s","by":"Claude Code","title":"Deploying the blog","blocks":[{"type":"progress","value":68.0,"label":"Uploading images"},
            {"type":"table","rows":[["Check","Result","Time"],["Tests","128 passed","12 s"],["Build","OK","42 s"]]},{"type":"buttons","items":["Stop","Show log"]}]}"""))
        draw("site", 1360, 1000)
        assertTrue(all(panel).filterIsInstance<Button>().size == 2)
    }
}
