package dev.yslee.maju

import android.annotation.SuppressLint
import android.graphics.Bitmap
import android.graphics.Matrix
import android.graphics.Rect
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CaptureRequest
import android.os.SystemClock
import android.util.Base64
import android.util.Size
import android.view.Surface
import androidx.activity.ComponentActivity
import androidx.camera.camera2.interop.Camera2CameraInfo
import androidx.camera.camera2.interop.Camera2Interop
import androidx.camera.camera2.interop.ExperimentalCamera2Interop
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.ImageCapture
import androidx.camera.core.ImageCaptureException
import androidx.camera.core.ImageProxy
import androidx.camera.core.resolutionselector.ResolutionSelector
import androidx.camera.core.resolutionselector.ResolutionStrategy
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.core.content.ContextCompat
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.face.Face
import com.google.mlkit.vision.face.FaceDetection
import com.google.mlkit.vision.face.FaceDetectorOptions
import java.io.ByteArrayOutputStream
import java.util.concurrent.Executors
import kotlin.math.abs
import kotlin.math.atan2
import kotlin.math.hypot
import kotlin.math.min

/** 화면 가운데에서 본 얼굴 방향. 로봇의 왼쪽과 위가 +다. */
class Look(val yaw: Float, val pitch: Float, val dist: Float, val smile: Float, val facing: Boolean, val eyes: Float, val count: Int)

/** 전면 카메라에서 얼굴만 찾는다. 영상은 저장하거나 보내지 않고, 사진은 봐 달라고 할 때 한 장만 보낸다. */
internal class Sight(private val activity: ComponentActivity, private val space: SpaceMonitor, private val onLook: (Look?, Long) -> Unit) {
    private val fast = lazy { detector(FaceDetectorOptions.PERFORMANCE_MODE_FAST) }
    private val careful = lazy { detector(FaceDetectorOptions.PERFORMANCE_MODE_ACCURATE) }
    @Volatile private var closed = false
    private var provider: ProcessCameraProvider? = null
    /** 켜면 느려지는 대신 옆얼굴과 어두운 얼굴을 더 잘 찾는다. */
    @Volatile var sharp = false
    /** 폰이 세로로 서 있는지. 카메라 위치와 사진 방향이 달라진다. */
    @Volatile var portrait = false
        set(value) {
            field = value
            analysis?.targetRotation = if (value) Surface.ROTATION_0 else Surface.ROTATION_90
            still?.targetRotation = if (value) Surface.ROTATION_0 else Surface.ROTATION_90
        }
    private var analysis: ImageAnalysis? = null
    private var still: ImageCapture? = null
    @Volatile var fps = 0f
        private set
    @Volatile var cost = 0f
        private set
    private var frameAt = 0L
    private var missed = 0
    private var place: Rect? = null
    @Volatile private var lensRatio = 0.8f
    @Volatile private var realtime = false
    private var watching: Int? = null
    private var lastSeen = 0L
    private var turnAt = 0L

    private fun detector(mode: Int) = FaceDetection.getClient(
        FaceDetectorOptions.Builder().setPerformanceMode(mode)
            .setClassificationMode(FaceDetectorOptions.CLASSIFICATION_MODE_ALL).setMinFaceSize(.06f).enableTracking().build())

    fun start(onUnavailable: () -> Unit) {
        val ready = ProcessCameraProvider.getInstance(activity)
        ready.addListener({
            if (closed) return@addListener
            try {
                bind(ready.get())
            } catch (_: Exception) {
                close()
                onUnavailable()
            }
        }, ContextCompat.getMainExecutor(activity))
    }

    fun close() {
        if (closed) return
        closed = true
        analysis?.clearAnalyzer()
        provider?.unbind(*listOfNotNull(analysis, still).toTypedArray())
        still = null
        analysis = null
        worker.execute {
            if (fast.isInitialized()) fast.value.close()
            if (careful.isInitialized()) careful.value.close()
        }
    }

    @androidx.annotation.OptIn(ExperimentalCamera2Interop::class)
    private fun bind(provider: ProcessCameraProvider) {
        this.provider = provider
        val sizes = ResolutionSelector.Builder().setResolutionStrategy(
            ResolutionStrategy(Size(640, 480), ResolutionStrategy.FALLBACK_RULE_CLOSEST_HIGHER_THEN_LOWER)).build()
        val builder = ImageAnalysis.Builder().setResolutionSelector(sizes).setTargetRotation(if (portrait) Surface.ROTATION_0 else Surface.ROTATION_90)
            .setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST)
        // 어두워도 오래 노출하지 않게 해서 고개가 돌 때 얼굴이 흐려지지 않게 한다.
        provider.getCameraInfo(CameraSelector.DEFAULT_FRONT_CAMERA).let { front ->
            Camera2CameraInfo.from(front).getCameraCharacteristic(CameraCharacteristics.CONTROL_AE_AVAILABLE_TARGET_FPS_RANGES)
                ?.filter { it.upper <= 30 }?.maxByOrNull { it.lower * 100 + it.upper }
                ?.let { Camera2Interop.Extender(builder).setCaptureRequestOption(CaptureRequest.CONTROL_AE_TARGET_FPS_RANGE, it) }
        }
        val analysis = builder.build()
        this.analysis = analysis
        analysis.setAnalyzer(worker, ::analyze)
        val shot = ImageCapture.Builder().setCaptureMode(ImageCapture.CAPTURE_MODE_MINIMIZE_LATENCY)
            .setTargetRotation(if (portrait) Surface.ROTATION_0 else Surface.ROTATION_90)
            .setResolutionSelector(ResolutionSelector.Builder().setResolutionStrategy(
                ResolutionStrategy(Size(1600, 1200), ResolutionStrategy.FALLBACK_RULE_CLOSEST_HIGHER_THEN_LOWER)).build()).build()
        // 두 가지를 함께 못 하는 카메라면 얼굴 찾기만 한다.
        val camera = try {
            provider.bindToLifecycle(activity, CameraSelector.DEFAULT_FRONT_CAMERA, analysis, shot).also { still = shot }
        } catch (_: IllegalArgumentException) {
            provider.unbind(analysis, shot)
            provider.bindToLifecycle(activity, CameraSelector.DEFAULT_FRONT_CAMERA, analysis)
        }
        val info = Camera2CameraInfo.from(camera.cameraInfo)
        realtime = info.getCameraCharacteristic(CameraCharacteristics.SENSOR_INFO_TIMESTAMP_SOURCE) == CameraCharacteristics.SENSOR_INFO_TIMESTAMP_SOURCE_REALTIME
        val focal = info.getCameraCharacteristic(CameraCharacteristics.LENS_INFO_AVAILABLE_FOCAL_LENGTHS)
        val sensor = info.getCameraCharacteristic(CameraCharacteristics.SENSOR_INFO_PHYSICAL_SIZE)
        if (focal != null && sensor != null) (focal.firstOrNull()?.div(maxOf(sensor.width, sensor.height)))
            ?.takeIf { it.isFinite() && it > 0 }?.let { lensRatio = it }
    }

    /** 한 장 찍어 base64 JPEG로 준다. 못 찍으면 null. 폰에는 남기지 않는다. */
    fun shoot(done: (String?) -> Unit) {
        val camera = still ?: return done(null)
        camera.takePicture(worker, object : ImageCapture.OnImageCapturedCallback() {
            override fun onCaptureSuccess(image: ImageProxy) = image.use {
                if (closed) return@use done(null)
                done(runCatching {
                    val whole = it.toBitmap()
                    val k = min(1f, 1280f / maxOf(whole.width, whole.height))
                    val turned = Bitmap.createBitmap(whole, 0, 0, whole.width, whole.height, Matrix().apply {
                        postScale(k, k)
                        postRotate(it.imageInfo.rotationDegrees.toFloat())
                    }, true)
                    val out = ByteArrayOutputStream()
                    turned.compress(Bitmap.CompressFormat.JPEG, 85, out)
                    Base64.encodeToString(out.toByteArray(), Base64.NO_WRAP)
                }.getOrNull())
            }
            override fun onError(e: ImageCaptureException) = done(null)
        })
    }

    @SuppressLint("UnsafeOptInUsageError")
    private fun analyze(proxy: ImageProxy) {
        if (closed) return proxy.close()
        val image = proxy.image ?: run { space.invalidate(); return proxy.close() }
        val turned = proxy.imageInfo.rotationDegrees % 180 != 0
        val width = if (turned) proxy.height else proxy.width
        val height = if (turned) proxy.width else proxy.height
        val taken = cameraTime(proxy.imageInfo.timestamp, realtime)
        val began = SystemClock.elapsedRealtime()
        if (frameAt > 0) fps += (1000f / maxOf(began - frameAt, 1) - fps) * .1f
        frameAt = began
        fun features(tracker: ScanTracks): org.json.JSONArray {
            val y = proxy.planes[0]
            return trackArray(tracker.sample(y.buffer, proxy.width, proxy.height, y.rowStride, y.pixelStride,
                proxy.imageInfo.rotationDegrees), lensRatio)
        }
        if (space.manualFrame(taken, portrait || height > width, ::features)) {
            cost += (SystemClock.elapsedRealtime() - began - cost) * .1f
            proxy.close()
            return
        }
        // 빠른 방식이 연달아 놓치면 꼼꼼한 방식으로 다시 찾는다.
        // 보고 있는 동안은 늘 빠른 방식으로 봐야 고개가 바로 따라간다.
        val task = try {
            val with = if (!space.enabled && missed > (if (sharp) 0 else 2) && (sharp || missed <= 40)) careful else fast
            with.value.process(InputImage.fromMediaImage(image, proxy.imageInfo.rotationDegrees))
        } catch (_: RuntimeException) {
            space.invalidate()
            return proxy.close()
        }
        task.addOnCompleteListener(worker) { result ->
            proxy.use {
                if (closed) return@use
                if (!result.isSuccessful) return@use space.invalidate()
                val faces = result.result
                val now = SystemClock.elapsedRealtime()
                cost += (now - began - cost) * .1f
                missed = if (faces.isEmpty()) missed + 1 else 0
                val age = (now - taken).let { if (it in 0..1000) it else 80 }
                onLook(choose(faces, now)?.let { measure(it, width, height, faces.size) }, age)
                if (space.enabled) {
                    val ratio = lensRatio
                    val upright = portrait
                    val closest = nearestFace(faces.map { it.boundingBox }, width, height, ratio * maxOf(width, height), upright)
                    space.frame(taken, closest, upright || height > width, ::features)
                }
            }
        }
    }

    /** 보던 얼굴을 계속 본다. 번호가 바뀌면 가장 가까운 자리의 얼굴로, 1초 넘게 놓치면 가장 큰 얼굴로 옮긴다. */
    private fun choose(faces: List<Face>, now: Long): Face? {
        val before = place.takeIf { now - lastSeen < 1000 }
        // 여럿이면 몇 초마다 다른 사람을 본다.
        if (faces.size < 2) turnAt = now + TURN
        else if (now > turnAt && before != null) {
            turnAt = now + TURN
            faces.filter { it.trackingId != watching }.maxByOrNull { it.boundingBox.width() }?.let {
                watching = it.trackingId
                place = it.boundingBox
                lastSeen = now
                return it
            }
        }
        val face = faces.firstOrNull { before != null && it.trackingId == watching }
            ?: before?.let { b ->
                faces.minByOrNull { hypot(it.boundingBox.exactCenterX() - b.exactCenterX(), it.boundingBox.exactCenterY() - b.exactCenterY()) }
            }
            ?: faces.maxByOrNull { it.boundingBox.width() } ?: return null
        watching = face.trackingId
        place = face.boundingBox
        lastSeen = now
        return face
    }

    private fun measure(face: Face, width: Int, height: Int, count: Int): Look {
        val focal = lensRatio * maxOf(width, height)
        val box = face.boundingBox
        val x = (width / 2f - box.exactCenterX()) / focal
        val y = (height / 2f - box.exactCenterY()) / focal
        val dist = (FACE_WIDTH * focal / box.width()).coerceIn(.2f, 4f)
        val left = dist * x - if (portrait) 0f else CAMERA_OFF
        val up = dist * y + if (portrait) CAMERA_OFF else 0f
        return Look(degrees(atan2(left, dist)), degrees(atan2(up, hypot(dist, left))), dist, face.smilingProbability ?: 0f,
            abs(face.headEulerAngleY) < 20 && abs(face.headEulerAngleX) < 20,
            ((face.leftEyeOpenProbability ?: 1f) + (face.rightEyeOpenProbability ?: 1f)) / 2, count)
    }

    private fun degrees(radians: Float) = Math.toDegrees(radians.toDouble()).toFloat()

    private companion object {
        // 카메라를 풀어도 뒤늦게 온 콜백이 프레임을 닫아야 한다.
        val worker = Executors.newSingleThreadExecutor()
        const val FACE_WIDTH = .15f
        const val TURN = 7000L
        /** 카메라와 화면 가운데 사이(m). 가로면 로봇 오른쪽, 세로면 위쪽이다. */
        const val CAMERA_OFF = .072f
    }
}

/** 일부 기기는 절전 시간을 빼고 센서 시간을 잰다. 촬영 시각을 모르면 분석 시작 시각으로 대체하지 않는다. */
internal fun cameraTime(timestampNs: Long, realtime: Boolean): Long {
    val ms = timestampNs / 1_000_000
    if (realtime) return ms
    val now = SystemClock.elapsedRealtime()
    if (now - ms in 0..250) return ms
    return ms + (now - System.nanoTime() / 1_000_000)
}
