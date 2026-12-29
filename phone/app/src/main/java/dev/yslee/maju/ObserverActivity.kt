package dev.yslee.maju

import android.Manifest.permission.CAMERA
import android.content.Context
import android.content.pm.PackageManager.PERMISSION_GRANTED
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.RectF
import android.hardware.camera2.CameraCharacteristics
import android.os.Bundle
import android.os.SystemClock
import android.view.Gravity
import android.view.View
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.view.WindowManager
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.activity.ComponentActivity
import androidx.activity.result.contract.ActivityResultContracts.RequestPermission
import androidx.camera.camera2.interop.Camera2CameraInfo
import androidx.camera.camera2.interop.ExperimentalCamera2Interop
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.ImageProxy
import androidx.camera.lifecycle.ProcessCameraProvider
import java.net.Proxy
import java.util.concurrent.TimeUnit
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener

internal fun observerRequest(ticket: String?, port: Int): Request? {
    if (ticket == null || !ticket.matches(Regex("[0-9a-fA-F]{64}")) || port !in 1..65535) return null
    return Request.Builder().url("ws://127.0.0.1:$port/observer").header("X-Maju-Observer", ticket).build()
}

class ObserverActivity : ComponentActivity() {
    private val zone = Zone()
    private lateinit var preview: ZonePreview
    private lateinit var action: Button
    private lateinit var status: TextView
    private lateinit var request: Request
    private var socket: WebSocket? = null
    private var provider: ProcessCameraProvider? = null
    private var camera: ImageAnalysis? = null
    private var realtime = false
    private val feed = ZoneFeed()
    private var lastAnalyzed = -125L
    private var lastTaken = -1L
    private var learningFrom = Long.MAX_VALUE
    private val stale = Runnable {
        zone.invalidate()
        preview.clear()
        status.setText(R.string.observer_invalid)
        action.isEnabled = false
    }
    private val permission = registerForActivityResult(RequestPermission()) { granted ->
        if (granted) connect() else stop()
    }

    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        if (state != null) return finish()
        request = observerRequest(intent.getStringExtra("ticket"), intent.getIntExtra("port", 0)) ?: return finish()
        intent.removeExtra("ticket")
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON or WindowManager.LayoutParams.FLAG_SECURE)
        val pad = (16 * resources.displayMetrics.density).toInt()
        preview = ZonePreview(this).apply { visibility = View.GONE }
        status = TextView(this).apply {
            setText(R.string.observer_consent)
            textSize = 17f
            gravity = Gravity.CENTER
            setTextColor(Color.WHITE)
        }
        action = Button(this).apply {
            setText(R.string.observer_allow)
            isAllCaps = false
            filterTouchesWhenObscured = true
            setOnClickListener {
                isEnabled = false
                status.setText(R.string.waiting)
                if (checkSelfPermission(CAMERA) == PERMISSION_GRANTED) connect() else permission.launch(CAMERA)
            }
        }
        val end = Button(this).apply {
            setText(R.string.stop)
            setTextColor(Color.WHITE)
            setBackgroundColor(0xffa31c29.toInt())
            setOnClickListener { stop() }
        }
        val controls = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(pad, pad, pad, pad)
            addView(ScrollView(context).apply {
                isFillViewport = true
                addView(status, MATCH_PARENT, WRAP_CONTENT)
            }, LinearLayout.LayoutParams(MATCH_PARENT, 0, 1f))
            addView(action, MATCH_PARENT, WRAP_CONTENT)
            addView(end, MATCH_PARENT, WRAP_CONTENT)
        }
        setContentView(LinearLayout(this).apply {
            setPadding(pad, pad, pad, pad)
            setOnApplyWindowInsetsListener { view, insets ->
                @Suppress("DEPRECATION")
                view.setPadding(pad + insets.systemWindowInsetLeft, insets.systemWindowInsetTop,
                    pad + insets.systemWindowInsetRight, insets.systemWindowInsetBottom)
                insets
            }
            addView(preview, LinearLayout.LayoutParams(0, MATCH_PARENT, 1.5f))
            addView(controls, LinearLayout.LayoutParams(0, MATCH_PARENT, 1f))
        })
    }

    private fun connect() {
        if (isFinishing || socket != null) return
        val client = OkHttpClient.Builder().proxy(Proxy.NO_PROXY).followRedirects(false).retryOnConnectionFailure(false)
            .connectTimeout(3, TimeUnit.SECONDS).pingInterval(2, TimeUnit.SECONDS).build()
        socket = client.newWebSocket(request, object : WebSocketListener() {
            override fun onOpen(webSocket: WebSocket, response: Response) = runOnUiThread {
                if (webSocket === socket) startCamera()
            }
            override fun onMessage(webSocket: WebSocket, text: String) = runOnUiThread {
                if (webSocket === socket) feed.receive(text)
            }
            override fun onClosing(webSocket: WebSocket, code: Int, reason: String) = runOnUiThread { stop() }
            override fun onClosed(webSocket: WebSocket, code: Int, reason: String) = runOnUiThread { stop() }
            override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) = runOnUiThread { stop() }
        })
    }

    @androidx.annotation.OptIn(ExperimentalCamera2Interop::class)
    private fun startCamera() {
        val ready = ProcessCameraProvider.getInstance(this)
        ready.addListener({
            if (socket == null) return@addListener
            runCatching {
                val cameras = ready.get()
                provider = cameras
                val analysis = ImageAnalysis.Builder().setOutputImageRotationEnabled(true)
                    .setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST).build()
                camera = analysis
                val rear = cameras.bindToLifecycle(this, CameraSelector.DEFAULT_BACK_CAMERA, analysis)
                realtime = Camera2CameraInfo.from(rear.cameraInfo).getCameraCharacteristic(CameraCharacteristics.SENSOR_INFO_TIMESTAMP_SOURCE) ==
                    CameraCharacteristics.SENSOR_INFO_TIMESTAMP_SOURCE_REALTIME
                analysis.setAnalyzer(mainExecutor) { frame -> frame.use { analyze(it) } }
                preview.visibility = View.VISIBLE
                preview.postDelayed(stale, Zone.TIMEOUT)
                action.setText(R.string.observer_learn)
                action.setOnClickListener {
                    learningFrom = SystemClock.elapsedRealtime()
                    zone.learn()
                    action.isEnabled = false
                    status.setText(R.string.observer_learning)
                }
            }.onFailure { stop() }
        }, mainExecutor)
    }

    private fun analyze(frame: ImageProxy) {
        val ws = socket ?: return
        val now = SystemClock.elapsedRealtime()
        if (now - lastAnalyzed < 120) return
        val taken = cameraTime(frame.imageInfo.timestamp, realtime)
        if (taken <= lastTaken || now - taken !in 0..250) {
            return stale.run()
        }
        lastTaken = taken
        val plane = frame.planes[0]
        preview.show(frame)
        if (learningFrom != Long.MAX_VALUE && taken < learningFrom) return
        val result = zone.read(Zone.sample(plane.buffer, frame.width, frame.height, plane.rowStride, plane.pixelStride), taken)
        lastAnalyzed = SystemClock.elapsedRealtime()
        val age = lastAnalyzed - taken
        if (age > 250) return stop()
        val packet = feed.packet(result, age.toInt())
        if (packet != null && (ws.queueSize() > 4096 || !ws.send(packet))) return stop()
        preview.removeCallbacks(stale)
        preview.postDelayed(stale, Zone.TIMEOUT)
        action.isEnabled = if (learningFrom == Long.MAX_VALUE) result.state == "learning" else result.state == "invalid"
        status.setText(when {
            result.state == "invalid" -> R.string.observer_invalid
            learningFrom == Long.MAX_VALUE -> R.string.observer_aim
            result.state == "learning" -> R.string.observer_learning
            result.state == "blocked" -> R.string.observer_blocked
            result.state == "clear" -> R.string.observer_clear
            else -> R.string.observer_invalid
        })
    }

    private fun stop() {
        socket?.cancel()
        socket = null
        feed.clear()
        camera?.let { it.clearAnalyzer(); provider?.unbind(it) }
        camera = null
        zone.invalidate()
        if (::preview.isInitialized) {
            preview.removeCallbacks(stale)
            preview.clear()
        }
        finish()
    }

    override fun onPause() {
        if (socket != null) stop()
        super.onPause()
    }

    override fun onStop() {
        stop()
        super.onStop()
    }
}

/** 분석한 프레임을 그대로 축소해 보여 준다. 별도 미리보기 스트림의 잘림이나 회전 차이를 피한다. */
private class ZonePreview(context: Context) : View(context) {
    private val paint = Paint().apply { color = Color.YELLOW; strokeWidth = 2f; style = Paint.Style.STROKE }
    private var image: Bitmap? = null

    fun show(frame: ImageProxy) {
        val plane = frame.planes[0]
        val y = plane.buffer
        val step = maxOf(1, maxOf(frame.width, frame.height) / 240)
        val w = frame.width / step
        val h = frame.height / step
        val pixels = IntArray(w * h) { i ->
            val offset = (i / w * plane.rowStride + i % w * plane.pixelStride) * step
            val value = y.get(y.position() + offset).toInt() and 255
            Color.rgb(value, value, value)
        }
        val bitmap = image?.takeIf { it.width == w && it.height == h } ?: Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
        bitmap.setPixels(pixels, 0, w, 0, 0, w, h)
        image = bitmap
        invalidate()
    }

    fun clear() {
        image = null
        invalidate()
    }

    override fun onDraw(canvas: Canvas) {
        val bitmap = image ?: return
        val scale = minOf(width.toFloat() / bitmap.width, height.toFloat() / bitmap.height)
        val w = bitmap.width * scale
        val h = bitmap.height * scale
        canvas.translate((width - w) / 2, (height - h) / 2)
        canvas.drawBitmap(bitmap, null, RectF(0f, 0f, w, h), null)
        val x = w * (1 - Zone.FRACTION) / 2
        val y = h * (1 - Zone.FRACTION) / 2
        canvas.drawRect(x, y, w - x, h - y, paint)
    }
}
