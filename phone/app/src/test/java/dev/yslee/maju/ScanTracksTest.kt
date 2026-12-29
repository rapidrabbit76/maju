package dev.yslee.maju

import java.nio.ByteBuffer
import kotlin.random.Random
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class ScanTracksTest {
    private val tracker = ScanTracks()

    private fun frame(pixel: (Int, Int) -> Int) =
        ByteBuffer.wrap(ByteArray(160 * 120) { pixel(it % 160, it / 160).toByte() })

    private fun sample(y: ByteBuffer, rotation: Int = 0) = tracker.sample(y, 160, 120, 160, 1, rotation)

    @Test
    fun followsShiftAtCameraResolutionWithLeftAndUpPositive() {
        val texture = Random(17).nextBytes(160 * 120)
        fun shifted(dx: Int, dy: Int): List<ScanTracks.Track> {
            val plane = ByteArray(640 * 480) {
                val x = (it % 640 - dx + 640) % 640
                val y = (it / 640 - dy + 480) % 480
                texture[y / 4 * 160 + x / 4]
            }
            return tracker.sample(ByteBuffer.wrap(plane), 640, 480, 640, 1, 0)
        }

        val first = shifted(0, 0)
        assertTrue(first.size in 12..48)
        assertTrue(first.all { it.id > 0 })
        assertEquals(first.size, first.distinctBy { it.id }.size)
        val next = shifted(20, -12).associateBy { it.id }
        val kept = first.filter { it.id in next }
        assertTrue(kept.size >= first.size * .75)
        for (before in kept) {
            val after = next.getValue(before.id)
            assertEquals(-20.0 / 640, after.x - before.x, 1e-6)
            assertEquals(12.0 / 640, after.y - before.y, 1e-6)
        }
    }

    @Test
    fun rotatesAnOffCenterCornerClockwiseWithoutMirroring() {
        val corner = frame { x, y -> if (x < 40 && y < 40) 230 else 20 }
        val expected = mapOf(0 to (.25 to .125), 90 to (-.125 to .25),
            180 to (-.25 to -.125), 270 to (.125 to -.25))
        for ((rotation, point) in expected) {
            val track = sample(corner, rotation).single()
            assertEquals(point.first, track.x, 2.0 / 160)
            assertEquals(point.second, track.y, 2.0 / 160)
        }
    }

    @Test
    fun respectsPlanePositionAndBothStridesWithoutMovingTheBuffer() {
        val pixels = Random(23).nextBytes(160 * 120)
        val padded = ByteBuffer.allocateDirect(7 + 333 * 119 + 319)
        for (i in pixels.indices) padded.put(7 + i / 160 * 333 + i % 160 * 2, pixels[i])
        padded.position(7)
        val expected = sample(ByteBuffer.wrap(pixels))
        assertTrue(expected.isNotEmpty())
        assertEquals(expected, ScanTracks().sample(padded, 160, 120, 333, 2, 0))
        assertEquals(7, padded.position())
    }

    @Test
    fun skipsFlatPlanesEdgesAndRepeatedCorners() {
        assertTrue(sample(frame { _, _ -> 120 }).isEmpty())
        assertTrue(sample(frame { x, _ -> if (x < 80) 210 else 25 }).isEmpty())
        val checker = frame { x, y -> if ((x / 4 + y / 4) % 2 == 0) 230 else 20 }
        assertTrue(sample(checker).isEmpty())
    }

    @Test
    fun dropsAnIdWhenTwoEquallyGoodMatchesAppear() {
        val one = frame { x, y -> if (x in 78..81 && y in 58..61) 255 else 0 }
        val two = frame { x, y -> if ((x in 71..74 || x in 85..88) && y in 58..61) 255 else 0 }
        val ids = sample(one).map { it.id }
        assertTrue(ids.isNotEmpty())
        assertTrue(sample(two).none { it.id in ids })
    }

    @Test
    fun keepsDistinctiveMatchesThroughAModestExposureChange() {
        val texture = Random(37).nextBytes(160 * 120)
        fun exposed(delta: Int) = frame { x, y -> 128 + texture[y * 160 + x] * 3 / 4 + delta }
        val first = sample(exposed(0))
        assertTrue(first.isNotEmpty())
        assertEquals(first, sample(exposed(15)))
    }

    @Test
    fun replacesPoorMatchesWithFreshIdsUntilReset() {
        val a = ByteBuffer.wrap(Random(8).nextBytes(160 * 120))
        val b = ByteBuffer.wrap(Random(9).nextBytes(160 * 120))
        val first = sample(a)
        val replaced = sample(b)
        assertTrue(replaced.isNotEmpty())
        assertTrue(replaced.minOf { it.id } > first.maxOf { it.id })
        tracker.reset()
        assertEquals(first, sample(a))
    }
}
