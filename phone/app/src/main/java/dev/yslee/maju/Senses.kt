package dev.yslee.maju

import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import android.os.BatteryManager
import android.os.SystemClock
import kotlin.math.atan2
import kotlin.math.sqrt

/** 움직임, 밝기, 가까움. 충전 단자가 오른쪽이면 가로, 아래면 세로다. */
class Senses(private val context: Context, private val link: Link, private val sight: () -> Pair<Float, Float>, private val onFeel: (String) -> Unit) : SensorEventListener {
    private val manager = context.getSystemService(SensorManager::class.java)
    private val battery = context.getSystemService(BatteryManager::class.java)
    var light = true
    var darkLux = 3f
    var proximity = true
    var motion = true
    /** 얼굴이 보이면 어둡지 않은 것이다. 이 폰의 밝기 센서는 10 lx 단위라 혼자서는 믿기 어렵다. */
    @Volatile var faceAt = 0L
    var onTurn: (Boolean) -> Unit = {}
    private var portrait = false
    private var turn = 0f
    private var pitch = 0f
    private var lux = 100f
    var near = false
        private set
    var onProximity: (Boolean) -> Unit = {}
    private var dark = false
    private var changeAt = 0L
    private var imuAt = 0L
    private var senseAt = 0L
    private var bumpAt = 0L
    private val tilt = Tilt()
    /** 팔이 움직이지 않는 동안에만 켠다. 스스로 움직인 것에 놀라면 안 된다. */
    @Volatile var loose = false
        set(value) {
            if (value != field) tilt.reset()
            field = value
        }

    fun start() {
        for ((type, rate) in listOf(
            Sensor.TYPE_GYROSCOPE to SensorManager.SENSOR_DELAY_GAME, Sensor.TYPE_GRAVITY to SensorManager.SENSOR_DELAY_GAME,
            Sensor.TYPE_LINEAR_ACCELERATION to SensorManager.SENSOR_DELAY_GAME,
            Sensor.TYPE_LIGHT to SensorManager.SENSOR_DELAY_NORMAL, Sensor.TYPE_PROXIMITY to SensorManager.SENSOR_DELAY_NORMAL)) {
            manager.getDefaultSensor(type)?.let { manager.registerListener(this, it, rate) }
        }
    }

    fun stop() {
        manager.unregisterListener(this)
        near = false
    }

    override fun onAccuracyChanged(sensor: Sensor?, accuracy: Int) {}

    override fun onSensorChanged(e: SensorEvent) {
        val now = SystemClock.elapsedRealtime()
        when (e.sensor.type) {
            Sensor.TYPE_GYROSCOPE -> {
                turn = Math.toDegrees(e.values[if (portrait) 1 else 0].toDouble()).toFloat()
                if (now - imuAt >= 30) {
                    imuAt = now
                    link.send("imu", "turn" to turn, "pitch" to pitch)
                }
            }
            Sensor.TYPE_GRAVITY -> {
                val (x, y, z) = e.values
                val now2 = if (portrait) !(x > 1.5f && x > y * 1.8f) else y > 1.5f && y > x * 1.8f
                if (now2 != portrait) {
                    portrait = now2
                    onTurn(portrait)
                }
                if (motion && loose && tilt.leans(now, e.values)) onFeel("tilt")
                pitch = Math.toDegrees(atan2(z, if (portrait) y else x).toDouble()).toFloat()
            }
            Sensor.TYPE_LINEAR_ACCELERATION -> {
                val force = sqrt(e.values.fold(0f) { sum, v -> sum + v * v })
                if (motion && loose && tilt.shaken(now, force)) onFeel("shaken")
                else if (motion && force > 7f && now - bumpAt > 350) {
                    bumpAt = now
                    onFeel("bump")
                }
            }
            Sensor.TYPE_LIGHT -> lux = e.values[0]
            Sensor.TYPE_PROXIMITY -> {
                val close = e.values[0] < minOf(e.sensor.maximumRange, 5f)
                if (close != near) onProximity(close)
                if (close && !near && proximity) onFeel("near")
                near = close
            }
        }
        if (now - senseAt > 500) {
            senseAt = now
            judgeLight(now)
            link.send("senses", "fps" to sight().first, "ms" to sight().second, "lux" to lux, "near" to near, "phone_temp" to heat(),
                "battery" to battery.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY))
        }
    }

    private fun heat() = (context.registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
        ?.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, 0) ?: 0) / 10f

    /** 손으로 잠깐 가린 것과 불을 끈 것을 구별하려고 몇 초 이어질 때만 바꾼다. */
    private fun judgeLight(now: Long) {
        val want = light && now - faceAt > 30_000 && if (dark) lux < darkLux * 2 + 2 else lux < darkLux && !near
        if (want == dark) {
            changeAt = now
        } else if (now - changeAt > if (want) 8000 else 800) {
            dark = want
            changeAt = now
            onFeel(if (dark) "dark" else "bright")
        }
    }
}
