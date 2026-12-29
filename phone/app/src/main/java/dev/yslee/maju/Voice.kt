package dev.yslee.maju

import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioTrack
import android.media.PlaybackParams
import android.os.SystemClock
import java.util.concurrent.LinkedBlockingQueue
import kotlin.concurrent.thread
import kotlin.math.PI
import kotlin.math.exp
import kotlin.math.min
import kotlin.math.pow
import kotlin.math.sin
import kotlin.math.sqrt
import kotlin.math.tanh

/** 높낮이가 from에서 to로 미끄러지는 짧은 기계음 하나. */
private class Chirp(val from: Double, val to: Double, val ms: Int, val rest: Int = 12, val bend: Double = 0.0)

/** 말 대신 내는 삐쀼 소리. 녹음이나 음성합성 없이 그 자리에서 만든다. */
class Voice {
    @Volatile var volume = .5f
    @Volatile var speechVolume = .8f
    /** 목소리만 빨라진다. 높낮이는 그대로다. */
    @Volatile var speechSpeed = 1f
    /** 켜면 글자마다 삐쀼 소리를 내지 않는다. 알림음은 그대로 난다. */
    @Volatile var aloud = false
    @Volatile private var busyUntil = 0L
    @Volatile private var accepting = false
    /** 삐쀼 소리 묶음이거나 Mac이 보낸 목소리 조각이다. */
    private val queue = LinkedBlockingQueue<Any>()
    private val echo = DoubleArray(RATE * 13 / 1000)
    private var echoAt = 0
    private var last = 7
    private val track = AudioTrack.Builder()
        .setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA)
            .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build())
        .setAudioFormat(AudioFormat.Builder().setSampleRate(RATE).setEncoding(AudioFormat.ENCODING_PCM_16BIT)
            .setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build())
        .setBufferSizeInBytes(AudioTrack.getMinBufferSize(RATE, AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_16BIT) * 4)
        .setTransferMode(AudioTrack.MODE_STREAM).build()
    private var speed = 1f
    /** 사람이 끼어들어 잠시 멈춘 중. */
    @Volatile private var held = false
    /** 값이 바뀌면 쓰던 소리를 버린다. */
    @Volatile private var turn = 0
    private val loud = FloatArray(LOUD)
    @Volatile private var loudAt = 0
    /** 최근 0.8초 동안 낸 소리의 가장 큰 크기. */
    val played get() = if (speaking) loud.max() else 0f

    /** 소리가 나는 동안에는 마이크가 자기 소리에 놀라지 않게 한다. */
    val speaking get() = SystemClock.elapsedRealtime() < busyUntil

    init {
        thread(name = "voice", isDaemon = true) { play() }
    }

    /** 자막 글자에 맞춘 소리. 같은 글자는 늘 비슷한 높이로 들린다. */
    fun letter(c: Char, mood: String) {
        if (aloud || queue.size > 2) return
        val base = when (mood) {
            "happy", "love" -> 560.0
            "surprised" -> 640.0
            "sad", "sleepy" -> 330.0
            "angry" -> 380.0
            else -> 450.0
        }
        when (c) {
            '?' -> say(Chirp(base * 1.1, base * 2.1, 170, 60))
            '!' -> say(Chirp(base * 1.9, base * 1.5, 70, 15), Chirp(base * 2.2, base * 2.0, 90, 50))
            '.', ',', '~' -> say(Chirp(base * 1.05, base * .7, 130, 90))
            else -> {
                val step = SCALE[(c.code * 7 + last) % SCALE.size]
                last = c.code % 11
                val f = base * 2.0.pow(step / 12.0)
                val slide = when (c.code % 5) { 0 -> 1.32; 1 -> .78; 2 -> 1.12; else -> .97 }
                say(Chirp(f, f * slide, 62 + c.code % 4 * 11, bend = if (c.code % 3 == 0) .09 else 0.0))
            }
        }
    }

    /** 새 목소리가 시작된다. 남은 옛 소리는 버린다. */
    fun begin() {
        drop()
        accepting = true
    }

    fun speech(pcm: ByteArray) {
        if (accepting && speechVolume > 0) queue.offer(pcm)
    }

    fun cue(name: String) {
        if (queue.any { it is ByteArray }) return
        when (name) {
            "listen" -> say(Chirp(520.0, 780.0, 70), Chirp(880.0, 1040.0, 80))
            "heard" -> say(Chirp(980.0, 740.0, 80))
            "surprised" -> say(Chirp(620.0, 1500.0, 130, bend = .1))
            "love" -> say(Chirp(700.0, 940.0, 90), Chirp(880.0, 1180.0, 90), Chirp(1050.0, 1320.0, 140, bend = .06))
            "flinch" -> say(Chirp(1200.0, 700.0, 70))
            "sleep" -> say(Chirp(520.0, 260.0, 420, bend = .03))
            "wake" -> say(Chirp(300.0, 700.0, 220), Chirp(780.0, 940.0, 90))
            "sad" -> say(Chirp(520.0, 430.0, 150), Chirp(410.0, 270.0, 260))
            "task" -> say(Chirp(660.0, 660.0, 70), Chirp(990.0, 990.0, 120))
        }
    }

    fun hush() {
        accepting = false
        drop()
    }

    private fun drop() {
        turn++
        queue.clear()
        runCatching {
            track.pause()
            track.flush()
        }
        busyUntil = 0
        held = false
    }

    fun hold() {
        held = true
        runCatching { track.pause() }
    }

    fun resume() {
        if (!held) return
        busyUntil = SystemClock.elapsedRealtime() + 700
        held = false
    }

    /** 멈춘 동안에는 기다렸다가 남은 자리부터 이어서 낸다. */
    private fun write(sound: ShortArray, rate: Float) {
        val mine = turn
        if (rate != speed) {
            speed = rate
            runCatching { track.playbackParams = PlaybackParams().setSpeed(rate).setPitch(1f) }
        }
        var at = 0
        while (at < sound.size && mine == turn) {
            if (held) {
                Thread.sleep(20)
                continue
            }
            if (track.playState != AudioTrack.PLAYSTATE_PLAYING) track.play()
            val n = minOf(PIECE, sound.size - at)
            loud[loudAt] = loudness(sound, at, n)
            loudAt = (loudAt + 1) % LOUD
            busyUntil = SystemClock.elapsedRealtime() + (sound.size - at) * 1000L / RATE + 350
            val done = track.write(sound, at, n)
            if (done < 0) return
            at += done
        }
    }

    private fun loudness(sound: ShortArray, from: Int, n: Int): Float {
        var sum = 0.0
        for (i in from until from + n) sum += sound[i].toDouble() * sound[i]
        return sqrt(sum / n).toFloat()
    }

    private fun say(vararg chirps: Chirp) {
        if (volume > 0) queue.offer(chirps.toList())
    }

    private fun play() {
        while (true) {
            val next = queue.take()
            val sounds = if (next is ByteArray) sequenceOf(decode(next)) else (next as List<*>).asSequence().map { render(it as Chirp) }
            for (sound in sounds) write(sound, if (next is ByteArray) speechSpeed else 1f)
            if (queue.isEmpty()) {
                write(ShortArray(RATE / 5), speed)
                if (queue.isEmpty() && !held) track.stop()
            }
        }
    }

    private fun decode(pcm: ByteArray) = ShortArray(pcm.size / 2) {
        (((pcm[it * 2 + 1].toInt() shl 8) or (pcm[it * 2].toInt() and 255)) * speechVolume).toInt().toShort()
    }

    /** 주파수 변조로 만든 금속성 음에 낮은 울림과 짧은 메아리를 섞는다. */
    private fun render(c: Chirp): ShortArray {
        val n = RATE * c.ms / 1000
        val out = ShortArray(n + RATE * c.rest / 1000)
        var phase = 0.0
        for (i in out.indices) {
            var v = 0.0
            if (i < n) {
                val k = i / n.toDouble()
                val f = c.from * (c.to / c.from).pow(k * k * (3 - 2 * k)) * (1 + c.bend * sin(2 * PI * 17 * i / RATE))
                phase += 2 * PI * f / RATE
                val body = sin(phase + 1.5 * exp(-2.2 * k) * sin(phase * 2.01)) + .28 * sin(phase * .5) + .16 * sin(phase * 3.02)
                val ring = 1 - .22 * (1 + sin(2 * PI * 63 * i / RATE)) / 2
                v = body * ring * min(1.0, i / (RATE * .005)) * min(1.0, (n - i) / (RATE * .016))
            }
            val wet = v + echo[echoAt] * .34
            echo[echoAt] = wet
            echoAt = (echoAt + 1) % echo.size
            out[i] = (tanh(wet * .7) * volume * 26000).toInt().toShort()
        }
        return out
    }

    private companion object {
        const val RATE = 22050
        const val PIECE = 882
        const val LOUD = 20
        val SCALE = intArrayOf(0, 2, 4, 7, 9, 12, 14, 7, 4, 16)
    }
}
