package dev.yslee.maju

import java.nio.ByteBuffer
import org.junit.Assert.*
import org.junit.Test

class ZoneTest {
    private val zone = Zone()
    private var now = 1000L
    private fun read(values: IntArray): ZoneResult {
        now += 125
        return zone.read(values, now)
    }
    private fun scene(light: (Int) -> Int = { if (it % 2 == 0) 80 else 170 }): IntArray {
        val y = ByteBuffer.allocate(5 + 410 * 150).apply { position(5) }
        for (row in 0 until 150) for (col in 0 until 200) {
            val v = if (row in 30..119 && col in 40..159) light((row - 30) / 15 * 8 + (col - 40) / 15) else 255
            y.put(5 + row * 410 + 2 * col, v.toByte())
        }
        return Zone.sample(y, 200, 150, 410, 2)
    }

    private fun learn() {
        zone.learn()
        val empty = scene()
        assertEquals("learning", read(empty).state)
        repeat(15) { read(empty) }
        assertEquals("clear", read(empty).state)
    }

    @Test fun requiresExplicitLearningAndKeepsStaticIntrusionsBlocked() {
        val empty = scene()
        repeat(20) { assertNotEquals("clear", read(empty).state) }
        learn()
        val occupied = scene { if (it == 9 || it == 47) 40 else if (it % 2 == 0) 80 else 170 }
        repeat(80) {
            val result = read(occupied)
            assertEquals("blocked", result.state)
            assertEquals(48, result.cells.size)
            assertEquals(listOf(9, 47), result.cells.indices.filter { result.cells[it] == 1 })
        }
        assertEquals("clear", read(empty).state)
    }

    @Test fun darkCoveredOrShiftedSceneRequiresFreshConfirmation() {
        for (bad in listOf(scene { 8 }, scene { 111 }, scene { 255 }, scene { if (it % 2 == 0) 170 else 80 })) {
            learn()
            assertEquals("invalid", read(bad).state)
            assertEquals("invalid", read(scene()).state)
        }
        zone.learn()
        assertEquals("invalid", read(scene { 0 }).state)
    }

    @Test fun intrusionWhileLearningDoesNotBecomeBaseline() {
        zone.learn()
        read(scene())
        val changed = scene { if (it == 0) 200 else if (it % 2 == 0) 80 else 170 }
        repeat(20) { assertEquals("invalid", read(changed).state) }
    }

    @Test fun cannotConfirmAViewWithTheLensCoveredEvenBeforeLearning() {
        assertEquals("invalid", read(scene { 4 }).state)
        assertEquals("learning", read(scene()).state)
        repeat(30) { assertEquals("learning", read(scene()).state) }
    }

    @Test fun stalePreviewClearsTheBaselineAndRequiresConfirmation() {
        learn()
        val empty = scene()
        assertEquals("clear", read(empty).state)
        now += 775
        assertEquals("invalid", read(empty).state)
        assertEquals("invalid", read(empty).state)
        learn()
    }
}
