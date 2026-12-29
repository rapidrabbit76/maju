package dev.yslee.maju

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class FeelTest {
    @Test
    fun knowsWhenSomeoneWasLooking() {
        val gaze = Gaze()
        assertFalse(gaze.since(0))
        for (i in 0 until 20) gaze.add(1000L + i * 100, i >= 10)
        assertFalse(gaze.since(1000))
        assertTrue(gaze.since(2000))
        assertFalse(gaze.since(2850))
    }

    @Test
    fun feelsLeaningOnceAndShaking() {
        val tilt = Tilt()
        val flat = floatArrayOf(9.8f, 0f, 0f)
        val side = floatArrayOf(6.9f, 6.9f, 0f)
        assertEquals(0, (0 until 100).count { tilt.leans(it * 20L, flat) })
        assertEquals(1, (100 until 300).count { tilt.leans(it * 20L, side) })
        assertFalse((0 until 4).any { tilt.shaken(10_000L + it * 100, 12f) })
        assertTrue(tilt.shaken(10_400, 12f))
        assertFalse((0 until 20).any { tilt.shaken(20_000L + it * 100, 5f) })
    }
}
