package dev.yslee.maju

import kotlin.math.abs
import kotlin.math.sin
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class OvertalkTest {
    /** 말소리처럼 오르내리는 크기. */
    private fun speech(i: Int, size: Float) = size * (.25f + .75f * abs(sin(i * .7f) * sin(i * .13f)))

    private fun loudest(i: Int) = (0 until 20).maxOf { speech(i - it, 6000f) }

    @Test
    fun hearsAPersonButNotItself() {
        for (back in listOf(.02f, .15f, .6f, 1.2f)) {
            val ear = Overtalk()
            repeat(4) {
                ear.reset()
                for (i in 0 until 500) assertFalse("메아리 $back, $i", ear.hear(speech(i - 4, 6000f) * back + 60, loudest(i)))
            }
            ear.reset()
            for (i in 0 until 60) ear.hear(speech(i - 4, 6000f) * back + 60, loudest(i))
            val loud = maxOf(3000f, 6000 * back * 3.2f)
            assertTrue("사람 $back", (60 until 110).any { ear.hear(speech(it - 4, 6000f) * back + loud * (.6f + .4f * abs(sin(it * .5f))), loudest(it)) })
        }
    }
}
