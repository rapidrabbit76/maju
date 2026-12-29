package dev.yslee.maju

import org.junit.Assert.*
import org.junit.Test

class SpaceTest {
    private val reports = mutableListOf<SpaceReport>()
    private var now = 1000L
    private var accepted = true
    private val space = SpaceMonitor({ now }) { reports.add(it); accepted }

    private fun enable() {
        space.configure(true, 0)
        space.echo(SpaceClock(123L, 1))
    }

    private fun frame(at: Long, cm: Int = 0, age: Long = 20) {
        now = at + age
        space.frame(at, if (cm > 0) Distance(cm, 15.0, -5.0) else null, false) { error("unexpected scan") }
    }

    @Test fun disabledBeforeOptInAndAfterDisconnect() {
        frame(1000)
        enable()
        frame(1010)
        frame(1100, 80)
        space.configure(false, 0)
        frame(1200)
        enable()
        frame(1300, 25)
        space.disconnect()
        frame(1400, 15)
        assertEquals(listOf(1, 2), reports.map { it.seq })
        assertFalse(reports.last().approach)
        enable()
        frame(1500)
        assertEquals(1, reports.last().seq)
    }

    @Test fun rejectsOldDuplicateOrFutureFramesAndLimitsRate() {
        enable()
        frame(1000, 60)
        frame(1040, 50)
        frame(1000, 50, 150)
        frame(1200, 40, 501)
        frame(1750, 35, -10)
        frame(1800, 30)
        assertEquals(listOf(60, 30), reports.map { it.cm })
        assertEquals(20, reports.last().age)
        assertFalse(reports.last().approach)
    }

    @Test fun sendsTheNextSlowCameraFrameBeforeTheGuardExpires() {
        enable()
        frame(1000, age = 207)
        frame(1067, age = 215)
        frame(1134, age = 251)
        frame(1268, age = 222)
        assertEquals(listOf(207, 215, 222), reports.map { it.age })
    }

    @Test fun extraReportsDoNotHideRapidApproachAcrossTwoFrames() {
        enable()
        frame(1000, 85)
        frame(1067, 81)
        frame(1134, 77)
        assertTrue(reports.last().approach)
        frame(1201)
        frame(1268, 70)
        assertFalse(reports.last().approach)
    }

    @Test fun proximityIsLatchedUntilFreshFrameAndNeverReplaysOne() {
        enable()
        space.proximity(true)
        space.proximity(false)
        assertTrue(reports.isEmpty())
        frame(1000)
        assertTrue(reports.single().near)
        frame(1100)
        assertFalse(reports.last().near)
        space.proximity(true)
        frame(1200)
        frame(1300)
        assertTrue(reports.last().near)
        space.proximity(false)
        frame(1400)
        assertFalse(reports.last().near)
    }

    @Test fun retriesProximityWithFreshMeasurementsUntilSocketAccepts() {
        enable()
        space.proximity(true)
        space.proximity(false)
        accepted = false
        frame(1000, 60)
        frame(1100, 50)
        accepted = true
        frame(1200, 40)
        frame(1300, 30)
        assertEquals(listOf(true, true, true, false), reports.map { it.near })
        assertEquals(listOf(60, 50, 40, 30), reports.map { it.cm })
    }

    @Test fun onlyRapidClosingBetweenFreshDetectionsFlagsApproach() {
        enable()
        frame(1000, 85)
        frame(1100, 83)
        frame(1200, 68)
        frame(1300)
        frame(1400, 45)
        space.invalidate()
        frame(1500, 25)
        assertEquals(listOf(false, false, true, false, false, false), reports.map { it.approach })
        assertEquals(0, reports[3].cm)
        assertEquals(0.0, reports[3].yaw, 0.0)
        assertEquals(0.0, reports[3].pitch, 0.0)
        assertEquals(-5.0, reports.last().pitch, 0.0)
    }

    @Test fun clockDoesNotEnableMonitoringOrSurviveDisableOrDisconnect() {
        space.echo(SpaceClock(100L, 1))
        assertFalse(space.enabled)
        space.configure(true, 0)
        space.proximity(true)
        space.proximity(false)
        frame(1000)
        assertTrue(reports.isEmpty())
        space.echo(SpaceClock(250L, 1))
        frame(1100)
        assertTrue(reports.single().near)
        space.configure(false, 0)
        space.configure(true, 0)
        frame(1200)
        assertEquals(1, reports.size)
        space.echo(SpaceClock(400L, 2))
        frame(1300)
        space.disconnect()
        space.configure(true, 0)
        frame(1400)
        assertEquals(2, reports.size)
    }
}
