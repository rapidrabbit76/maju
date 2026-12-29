package dev.yslee.maju

import android.content.Intent
import android.graphics.Rect
import android.view.View
import android.view.ViewGroup
import android.widget.Button
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34])
class MonitoringTest {
    @Test fun manualScanSendsGeometryBeforeSlowFaceDetectionWithoutCertifyingSafety() {
        var now = 1000L
        val packets = mutableListOf<JSONObject>()
        val space = SpaceMonitor({ now }) { packets.add(it.json()) }
        space.configure(true, 7, manual = true)
        space.echo(SpaceClock(900L, 1))
        assertTrue(space.manualFrame(now, false) { JSONArray("[[1,0.12,0.25]]") })
        now += 304
        space.frame(1000, null, false) { error("old face result") }
        val packet = packets.single()
        assertEquals("scan", packet.getString("t"))
        assertEquals(7, packet.getInt("scan"))
        assertEquals(0, packet.getInt("age"))
        assertEquals(1, packet.getJSONArray("tracks").length())
        assertFalse(packet.has("cm"))
        assertFalse(packet.has("near"))
        assertTrue(space.manualFrame(now, true) { error("portrait") })
        assertTrue(packets.last().getBoolean("portrait"))
        assertFalse(packets.last().has("tracks"))
        space.configure(true, 0)
        assertFalse(space.manualFrame(now, false) { error("finished") })
    }

    @Test fun manualSamplesRequireClockAndCannotOutliveScan() {
        var now = 1000L
        val packets = mutableListOf<JSONObject>()
        val space = SpaceMonitor({ now }) { packets.add(it.json()) }
        space.configure(true, 4, manual = true)
        assertTrue(space.manualFrame(now, false) { error("no clock") })
        space.echo(SpaceClock(100L, 1))
        space.manualFrame(now, false) { now += 550; JSONArray() }
        space.manualFrame(now, false) { space.configure(true, 5, manual = true); JSONArray() }
        space.manualFrame(now, false) { space.disconnect(); JSONArray() }
        assertTrue(packets.isEmpty())
        space.configure(true, 6)
        space.echo(SpaceClock(101L, 1))
        assertFalse(space.manualFrame(now, false) { error("automatic") })
        space.frame(now, Distance(24,0.0,0.0), false) { JSONArray() }
        assertEquals(24, packets.single().getInt("cm"))
    }

    @Test fun nearestIncludesOffAxisAndUsesUnclampedFaceWidth() {
        val center = Rect(280, 200, 360, 280)
        val side = Rect(0, 0, 240, 240)
        val near = nearestFace(listOf(center, side), 640, 480, 480f, false)!!
        assertEquals(30, near.cm)
        assertTrue(near.yaw > 0 && near.pitch > 0)
        assertEquals(15, nearestFace(listOf(Rect(0, 0, 480, 480)), 640, 480, 480f, true)!!.cm)
        assertEquals(500, nearestFace(listOf(Rect(0, 0, 2, 2)), 640, 480, 480f, true)!!.cm)
        assertNull(nearestFace(emptyList(), 640, 480, 480f, true))
    }

    @Test fun samplesOnlyActiveHorizontalScanAndKeepsSequence() {
        val reports = mutableListOf<SpaceReport>()
        val trackers = mutableListOf<ScanTracks>()
        var now = 1000L
        val space = SpaceMonitor({ now }, { reports.add(it) })
        fun send(portrait: Boolean = false) {
            space.frame(now, null, portrait) { trackers.add(it); JSONArray() }
            now += 100
        }
        space.configure(true, 4)
        space.echo(SpaceClock(100L, 1))
        send(); send(); send(true)
        space.configure(true, 0)
        send()
        space.configure(true, 5)
        send()
        space.disconnect()
        space.configure(true, 5)
        space.echo(SpaceClock(500L, 2))
        send()
        assertEquals(listOf(4, 4, 0, 0, 5, 5), reports.map { it.scan })
        assertEquals(listOf(1, 2, 3, 4, 5, 1), reports.map { it.seq })
        assertEquals(4, trackers.size)
        assertSame(trackers[0], trackers[1])
        assertNotSame(trackers[1], trackers[2])
        assertNotSame(trackers[2], trackers[3])
        val point = trackArray(listOf(ScanTracks.Track(7, .15, -.24)), .6f).getJSONArray(0)
        assertEquals(3, point.length())
        assertEquals(7, point.getInt(0))
        assertEquals(.25, point.getDouble(1), .0001)
        assertEquals(-.4, point.getDouble(2), .0001)
    }

    @Test fun scanSendsHazardBeforeSlowFeatureExtractionAndDoesNotReplayIt() {
        var now = 1000L
        val packets = mutableListOf<JSONObject>()
        val space = SpaceMonitor({ now }) { packets.add(it.json()) }
        space.configure(true, 7)
        space.echo(SpaceClock(100L, 1))
        now = 1210L
        space.frame(1000, Distance(32, 0.0, 0.0), false) {
            assertEquals(32, packets.single().getInt("cm"))
            now += 60
            JSONArray()
        }
        assertEquals(1, packets.size)
        assertFalse(packets.first().has("tracks"))
        assertEquals(210, packets.first().getInt("age"))
    }

    @Test fun splitScanSendsGuardFirstAndOnlyGeometryAfterSampling() {
        var now = 1000L
        val packets = mutableListOf<JSONObject>()
        val space = SpaceMonitor({ now }) { packets.add(it.json()) }
        space.configure(true, 7, split = true)
        space.echo(SpaceClock(100L, 1))
        now += 210
        space.frame(1000, null, false) {
            assertEquals("space", packets.single().getString("t"))
            assertEquals(7, packets.single().getInt("scan"))
            assertFalse(packets.single().has("tracks"))
            now += 60
            space.echo(SpaceClock(160L, 1))
            JSONArray("[[7,0.1,0.2]]")
        }
        assertEquals(listOf(210, 270), packets.map { it.getInt("age") })
        assertEquals(listOf(1, 2), packets.map { it.getInt("seq") })
        assertEquals("scan", packets.last().getString("t"))
        assertEquals(160L, packets.last().getLong("stamp"))
        assertFalse(packets.last().has("near"))
        now += 100
        space.frame(now, null, false) { space.configure(true, 8, split = true); JSONArray() }
        assertEquals(3, packets.size)
        assertEquals("space", packets.last().getString("t"))
    }

    @Test fun dropsInFlightScanOnChangeAndChecksAgeAfterSampling() {
        var now = 1000L
        val reports = mutableListOf<SpaceReport>()
        val space = SpaceMonitor({ now }, { reports.add(it) })
        space.configure(true, 1)
        space.echo(SpaceClock(100L, 1))
        space.frame(now, null, false) {
            space.configure(true, 2)
            JSONArray()
        }
        now += 100
        space.frame(now, null, false) { now += 300; JSONArray() }
        space.frame(now, null, false) { JSONArray() }
        assertEquals(2, reports.single().scan)
        assertEquals(1, reports.single().seq)
        now += 100
        space.frame(now, null, false) { space.disconnect(); JSONArray() }
        assertEquals(1, reports.size)
    }

    @Test fun observerRestrictsEndpointAndPayload() {
        val ticket = "aB12".repeat(16)
        for (bad in listOf(null, ticket.drop(1), ticket + "0", "x".repeat(64))) assertNull(observerRequest(bad, 8420))
        for (bad in listOf(-1, 0, 65536)) assertNull(observerRequest(ticket, bad))
        val request = observerRequest(ticket, 8420)!!
        assertEquals("http://127.0.0.1:8420/observer", request.url.toString())
        assertEquals(ticket, request.header("X-Maju-Observer"))
        val clock = SpaceClock.parse(JSONObject("""{"t":"space_clock","stamp":1750000000123,"epoch":7}"""))!!
        val packet = JSONObject(Zone().read(IntArray(48 * 36), 1000).json(2, 19, clock))
        assertEquals(setOf("t", "seq", "age", "state", "cells", "stamp", "epoch"), packet.keys().asSequence().toSet())
        assertEquals(1750000000123L, packet.get("stamp"))
        assertEquals(7, packet.get("epoch"))
        assertEquals("zone", packet.getString("t"))
        assertEquals(2, packet.getInt("seq"))
        assertEquals(19, packet.getInt("age"))
        assertEquals(48, packet.getJSONArray("cells").length())
    }

    @Test fun onlyPositiveIntegerServerClocksAreAccepted() {
        fun parse(t: String, stamp: String, epoch: String) = SpaceClock.parse(JSONObject("""{"t":"$t","stamp":$stamp,"epoch":$epoch}"""))
        assertNull(parse("space", "1", "1"))
        for (value in listOf("0", "-1", "null", "1.5", "\"42\"", "true")) {
            assertNull(parse("space_clock", value, "1"))
            assertNull(parse("space_clock", "1", value))
        }
        assertEquals(4294967295L, parse("space_clock", "1", "4294967295")!!.epoch)
        assertNotNull(parse("space_clock", "99", "2"))
    }

    @Test fun observerWaitsForClockAndEchoesOnlyLatestValidPair() {
        val feed = ZoneFeed()
        val result = ZoneResult("learning")
        feed.receive("bad json")
        feed.receive("""{"t":"space_clock","stamp":0,"epoch":3}""")
        assertNull(feed.packet(result, 5))
        feed.receive("""{"t":"space_clock","stamp":1750000000000,"epoch":3}""")
        val first = JSONObject(feed.packet(result, 7)!!)
        assertEquals(1, first.getInt("seq"))
        assertEquals(1750000000000L, first.getLong("stamp"))
        assertEquals(3, first.getInt("epoch"))
        feed.receive("""{"t":"space_clock","stamp":1750000000150,"epoch":4}""")
        feed.receive("""{"t":"space_clock","stamp":1750000000300}""")
        val next = JSONObject(feed.packet(ZoneResult("blocked"), 12)!!)
        assertEquals(2, next.getInt("seq"))
        assertEquals(1750000000150L, next.getLong("stamp"))
        assertEquals(4, next.getInt("epoch"))
        feed.clear()
        assertNull(feed.packet(result, 10))
    }

    @Test fun mainEchoUsesLatestPairEvenWhenClockChangesDuringSampling() {
        var now = 1000L
        val packets = mutableListOf<JSONObject>()
        val space = SpaceMonitor({ now }) { packets.add(it.json()) }
        space.configure(true, 0)
        space.echo(SpaceClock(1750000000000L, 2))
        space.frame(now, null, false) { error("unexpected scan") }
        space.configure(true, 6)
        now += 150
        space.frame(now, null, false) {
            space.echo(SpaceClock(1750000000150L, 3))
            JSONArray()
        }
        assertEquals(listOf(1750000000000L, 1750000000150L), packets.map { it.get("stamp") })
        assertEquals(listOf(2L, 3L), packets.map { it.getLong("epoch") })
        assertEquals(listOf(1, 2), packets.map { it.getInt("seq") })
        assertEquals("space", packets.last().getString("t"))
        assertEquals(6, packets.last().getInt("scan"))
        assertEquals(0, packets.last().getJSONArray("tracks").length())
    }

    @Test fun observerRequiresLaunchExtrasAndVisibleConsent() {
        val bad = Robolectric.buildActivity(ObserverActivity::class.java).create().get()
        assertTrue(bad.isFinishing)
        val intent = Intent().putExtra("ticket", "a".repeat(64)).putExtra("port", 8420)
        val controller = Robolectric.buildActivity(ObserverActivity::class.java, intent).setup()
        val activity = controller.get()
        fun buttons(v: View): List<Button> = when (v) {
            is Button -> listOf(v)
            is ViewGroup -> (0 until v.childCount).flatMap { buttons(v.getChildAt(it)) }
            else -> emptyList()
        }
        val shown = buttons(activity.window.decorView).filter { it.isShown }
        assertTrue(shown.any { it.text == activity.getString(R.string.observer_allow) && it.filterTouchesWhenObscured })
        assertTrue(shown.any { it.text == activity.getString(R.string.stop) })
        controller.pause().stop()
        assertTrue(activity.isFinishing)
    }
}
