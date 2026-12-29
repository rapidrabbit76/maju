package dev.yslee.maju

import android.graphics.Rect
import kotlin.math.atan2
import kotlin.math.hypot
import kotlin.math.roundToInt
import org.json.JSONArray
import org.json.JSONObject

internal class SpaceClock(val stamp: Long, val epoch: Long) {
    fun packet(type: String, seq: Int, age: Int): JSONObject = JSONObject().put("t", type)
        .put("seq", seq).put("age", age).put("stamp", stamp).put("epoch", epoch)

    companion object {
        private fun integer(value: Any?): Long? = when (value) {
            is Int -> value.toLong()
            is Long -> value
            else -> null
        }

        fun parse(message: JSONObject): SpaceClock? {
            if (message.opt("t") != "space_clock") return null
            val stamp = integer(message.opt("stamp")) ?: return null
            val epoch = integer(message.opt("epoch")) ?: return null
            return if (stamp > 0 && epoch > 0) SpaceClock(stamp, epoch) else null
        }
    }
}

internal class Distance(val cm: Int, val yaw: Double, val pitch: Double)

internal fun nearestFace(boxes: List<Rect>, width: Int, height: Int, focal: Float, portrait: Boolean): Distance? {
    val box = boxes.maxByOrNull { it.width() } ?: return null
    val cm = 15.0 * focal / box.width().coerceAtLeast(1)
    val left = cm * (width / 2.0 - box.exactCenterX()) / focal - if (portrait) 0.0 else 7.2
    val up = cm * (height / 2.0 - box.exactCenterY()) / focal + if (portrait) 7.2 else 0.0
    return Distance(cm.roundToInt().coerceIn(1, 500), Math.toDegrees(atan2(left, cm)), Math.toDegrees(atan2(up, hypot(cm, left))))
}

internal fun trackArray(points: List<ScanTracks.Track>, lensRatio: Float) = JSONArray().apply {
    for (point in points) put(JSONArray().put(point.id).put(point.x / lensRatio).put(point.y / lensRatio))
}

internal class SpaceReport(val seq: Int, val age: Int, val near: Boolean, val cm: Int, val approach: Boolean,
                          val yaw: Double, val pitch: Double, val scan: Int, val tracks: JSONArray?, private val echo: SpaceClock,
                           private val geometryOnly: Boolean = false) {
    fun json(): JSONObject {
        if (geometryOnly) return echo.packet("scan", seq, age).put("scan", scan).put("portrait", tracks == null).put("tracks", tracks)
        val packet = echo.packet("space", seq, age).put("near", near).put("cm", cm).put("approach", approach)
            .put("yaw", yaw).put("pitch", pitch)
        if (scan > 0) packet.put("scan", scan).put("tracks", tracks)
        return packet
    }
}

/** 센서와 설정은 메인 스레드에서, 영상은 분석 스레드에서 온다. */
internal class SpaceMonitor(private val clock: () -> Long, private val send: (SpaceReport) -> Boolean) {
    @Volatile var enabled = false
        private set
    private var since = 0L
    private var scan = 0
    private var manual = false
    private var split = false
    private var tracker: ScanTracks? = null
    private var seq = 0
    private var sent = -100L
    private var previousAt = -1L
    private val distances = ArrayDeque<Pair<Long, Int>>()
    private var near = false
    private var pulse = false
    private var serverClock: SpaceClock? = null

    @Synchronized fun echo(value: SpaceClock) {
        if (enabled) serverClock = value
    }

    @Synchronized fun configure(on: Boolean, id: Int, manual: Boolean = false, split: Boolean = false) {
        val next = if (on && id > 0) id else 0
        val hand = next > 0 && manual
        if (enabled == on && next == scan && this.manual == hand && this.split == split) return
        since = clock()
        scan = next
        this.manual = hand
        this.split = split
        tracker = if (scan > 0) ScanTracks() else null
        if (!on) {
            serverClock = null
            pulse = false
        }
        distances.clear()
        enabled = on
    }

    @Synchronized fun disconnect() {
        configure(false, 0)
        seq = 0
        sent = -100L
        previousAt = -1L
        near = false
    }

    @Synchronized fun proximity(close: Boolean) {
        near = close
        if (enabled && close) pulse = true
    }

    @Synchronized fun invalidate() {
        distances.clear()
    }

    fun manualFrame(taken: Long, portrait: Boolean, sample: (ScanTracks) -> JSONArray): Boolean {
        val active = synchronized(this) {
            if (!manual) return false
            val now = clock()
            if (serverClock == null || taken < since || taken <= previousAt || now - sent < 75 || now - taken !in 0..350) return true
            tracker ?: return true
        }
        val tracks = if (portrait) null else sample(active)
        synchronized(this) {
            val echo = serverClock ?: return true
            val now = clock()
            if (active !== tracker || !manual || now - taken !in 0..350) return true
            sent = now
            previousAt = taken
            send(SpaceReport(++seq, (now - taken).toInt(), false, 0, false, 0.0, 0.0, scan, tracks, echo, geometryOnly = true))
        }
        return true
    }

    fun frame(taken: Long, face: Distance?, portrait: Boolean, sample: (ScanTracks) -> JSONArray) {
        val active = synchronized(this) {
            val now = clock()
            if (manual || serverClock == null || taken < since || taken <= previousAt) return
            if (now - taken !in 0..250) return invalidate()
            val urgent = pulse || near || face != null && face.cm <= 35
            if (!urgent && now - sent < 50) return
            val features = tracker.takeUnless { portrait }
            if (features == null || urgent || split) {
                if (!report(taken, face, null, if (features != null && split) scan else 0)) return
                if (urgent || features == null) return
            }
            features
        }
        val tracks = sample(active)
        synchronized(this) {
            if (manual || active !== tracker || taken < since) return
            if (!split) {
                report(taken, face, tracks, scan)
                return
            }
            val age = clock() - taken
            val echo = serverClock ?: return
            if (age in 0..350) send(SpaceReport(++seq, age.toInt(), false, 0, false, 0.0, 0.0, scan, tracks, echo, geometryOnly = true))
        }
    }

    private fun report(taken: Long, face: Distance?, tracks: JSONArray?, id: Int): Boolean {
        val echo = serverClock ?: return false
        val now = clock()
        val age = now - taken
        if (age !in 0..250) {
            invalidate()
            return false
        }
        val cm = face?.cm ?: 0
        while (distances.isNotEmpty() && taken - distances.first().first > 400) distances.removeFirst()
        val approach = cm > 0 && distances.any { (at, distance) ->
            val change = distance - cm
            change >= 6 && change * 1000 >= 50 * (taken - at)
        }
        if (cm > 0) distances.addLast(taken to cm) else distances.clear()
        previousAt = taken
        sent = now
        val report = SpaceReport(++seq, age.toInt(), near || pulse, cm, approach, face?.yaw ?: 0.0, face?.pitch ?: 0.0,
            id, tracks, echo)
        if (!send(report)) return false
        pulse = false
        return true
    }
}
