package dev.yslee.maju

import android.annotation.SuppressLint
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.media.audiofx.AcousticEchoCanceler
import android.os.Handler
import android.os.Looper
import kotlin.concurrent.thread
import kotlin.math.max
import kotlin.math.sqrt

/** 두드리면 듣기 시작하고, 말이 끝나면 스스로 멈춘다. 큰 소리 감지는 크기만 재고 소리는 버린다. */
class Ear(private val link: Link, private val onState: (Boolean, Float) -> Unit, private val onLoud: () -> Unit) {
    private val main = Handler(Looper.getMainLooper())
    @Volatile private var talking = false
    @Volatile private var recorder: Thread? = null
    @Volatile var startle = 0f
        set(value) {
            field = value
            ensure()
        }
    /** 켜면 말소리가 들릴 때만 Mac으로 보내 이름을 불렀는지 확인한다. */
    @Volatile var auto = false
        set(value) {
            field = value
            ensure()
        }
    /** 켜면 로봇이 말하는 동안에도 듣는다. */
    @Volatile var barge = false
    var played: () -> Float = { 0f }
    /** 이만큼(ms) 거슬러 올라간 때부터 사람이 로봇을 보고 있었는지. */
    var gazed: (Long) -> Boolean = { false }
    var onBarge: () -> Unit = {}
    var onQuiet: () -> Unit = {}
    private val overtalk = Overtalk()

    /** 말하기 시작할 때 부른다. */
    fun attend() {
        if (barge && recorder == null && allowed) run()
    }

    val listening get() = talking && !checking
    @Volatile private var checking = false

    private fun ensure() {
        if ((startle > 0 || auto) && recorder == null && allowed) run()
    }

    /** 로봇이 스스로 내는 소리가 나는 중인지. */
    var muted: () -> Boolean = { false }

    var allowed = false
        set(value) {
            field = value
            ensure()
        }

    fun listen() {
        if (!allowed || listening) return
        checking = false
        talking = true
        if (recorder == null) run()
    }

    fun cancel() {
        talking = false
    }

    @Synchronized fun stop() {
        recorder = null
        allowed = false
        auto = false
        barge = false
        startle = 0f
        checking = false
        talking = false
        main.removeCallbacksAndMessages(null)
        onState(false, 0f)
    }

    @SuppressLint("MissingPermission")
    private fun run() {
        val worker = thread(name = "ear", start = false) {
            var mic: AudioRecord? = null
            var aec: AcousticEchoCanceler? = null
            try {
                if (recorder !== Thread.currentThread()) return@thread
                val size = max(AudioRecord.getMinBufferSize(RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT), FRAME * 8)
                mic = AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION, RATE, AudioFormat.CHANNEL_IN_MONO,
                    AudioFormat.ENCODING_PCM_16BIT, size)
                if (mic.state == AudioRecord.STATE_INITIALIZED && recorder === Thread.currentThread()) {
                    if (barge && AcousticEchoCanceler.isAvailable()) aec = runCatching { AcousticEchoCanceler.create(mic.audioSessionId)?.apply { enabled = true } }.getOrNull()
                    mic.startRecording()
                    loop(mic, aec?.enabled == true)
                }
            } catch (_: SecurityException) {
                // 권한 확인과 녹음 시작 사이에도 권한을 거둘 수 있다.
            } catch (_: IllegalStateException) {
                // 다른 앱이 마이크를 먼저 쓰기 시작했다.
            } finally {
                aec?.release()
                mic?.release()
                synchronized(this) {
                    if (recorder === Thread.currentThread()) {
                        recorder = null
                        talking = false
                        main.post { onState(false, 0f) }
                    }
                }
            }
        }
        recorder = worker
        worker.start()
    }

    private fun loop(mic: AudioRecord, aec: Boolean) {
        val buffer = ByteArray(FRAME * 2)
        val before = ArrayDeque<ByteArray>()
        var open = false
        var own = false
        var over = false
        var idle = 0
        var floor = 200f
        var spoke = 0
        var quiet = 0
        var total = 0
        var burst = 0
        var rest = 0
        fun process(n: Int) {
            val self = !open && muted()
            idle = if (barge && muted()) 0 else idle + 1
            val raw = loudness(buffer, n)
            val level = if (self) 0f else raw
            val voice = level > max(floor * 2.6f, 350f)
            if (!voice && level > 0) floor += (level - floor) * .05f
            if (rest > 0) rest--
            if (!open) {
                before.addLast(buffer.copyOf(n))
                if (before.size > 12) before.removeFirst()
                burst = if (voice) burst + 1 else 0
                if (self && barge && !talking) {
                    if (overtalk.hear(raw, played())) {
                        overtalk.reset()
                        over = true
                        own = true
                        checking = true
                        talking = true
                        onBarge()
                    }
                } else overtalk.reset()
                if (startle > 0 && level > 22000 - startle * 180 && rest == 0) {
                    rest = 50
                    main.post(onLoud)
                }
                if (auto && !talking && burst >= 4 && rest == 0) {
                    own = true
                    checking = true
                    talking = true
                }
            }
            // 이름을 확인하던 중에 화면을 두드리면 정식 듣기로 바꾼다.
            if (own && !checking) {
                own = false
                over = false
            }
            if (talking && !open) {
                open = true
                spoke = 0
                quiet = 0
                total = 0
                link.send("listen")
                for (b in before) link.audio(b, b.size)
                before.clear()
            } else if (open && talking) {
                link.audio(buffer, n)
            }
            if (open) {
                total++
                if (voice) {
                    spoke++
                    quiet = 0
                } else {
                    quiet++
                }
                val done = spoke >= 4 && quiet >= 22 || spoke < 4 && total > (if (own) 30 else 200) || total > (if (own) 300 else 1000)
                if (total % 2 == 0 && !own) main.post { onState(true, (level / 6000f).coerceIn(0f, 1f)) }
                if (done || !talking) {
                    link.send("audio_end", "cancel" to (spoke < 4 || !talking), "auto" to own, "gaze" to (own && gazed(total * 40L)), "barge" to over, "gain" to overtalk.gain, "aec" to aec)
                    if (over && (spoke < 4 || !talking)) main.post(onQuiet)
                    over = false
                    val quietly = own
                    own = false
                    checking = false
                    open = false
                    talking = false
                    burst = 0
                    rest = if (quietly) 4 else 25
                    if (!quietly) main.post { onState(false, 0f) }
                }
            }
        }
        while (recorder === Thread.currentThread() && (talking || startle > 0 || auto || idle < 50)) {
            val n = mic.read(buffer, 0, buffer.size)
            if (n <= 0) return
            synchronized(this) {
                if (recorder !== Thread.currentThread()) return
                process(n)
            }
        }
    }

    private fun loudness(b: ByteArray, n: Int): Float {
        var sum = 0.0
        for (i in 0 until n - 1 step 2) {
            val v = (b[i + 1].toInt() shl 8) or (b[i].toInt() and 255)
            sum += v.toDouble() * v
        }
        return sqrt(sum / (n / 2)).toFloat()
    }

    private companion object {
        const val RATE = 16000
        const val FRAME = 640
    }
}
