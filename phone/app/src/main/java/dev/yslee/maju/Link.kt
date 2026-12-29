package dev.yslee.maju

import android.os.Handler
import android.os.Looper
import java.net.Proxy
import java.util.concurrent.TimeUnit
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import okio.ByteString
import okio.ByteString.Companion.toByteString
import org.json.JSONException
import org.json.JSONObject

/** Mac 서버와 이어진 양방향 통로. 끊기면 스스로 다시 붙는다. */
class Link(private val version: Long, private val air: Air, private val onMessage: (JSONObject) -> Unit, private val onSound: (ByteArray) -> Unit,
    private val onChange: (Boolean) -> Unit) {
    private val main = Handler(Looper.getMainLooper())
    private val http = OkHttpClient.Builder().proxy(Proxy.NO_PROXY).followRedirects(false).pingInterval(3, TimeUnit.SECONDS)
        .connectTimeout(2, TimeUnit.SECONDS).build()
    /** 지금 붙은 곳에서 파일을 받을 때 쓰는 주소와 통로. */
    var base = USB
        private set
    var client = http
        private set
    private var turn = 0
    @Volatile private var socket: WebSocket? = null
    @Volatile var online = false
        private set
    var token = ""
        private set
    private var running = false
    private val retry = Runnable { connect() }

    fun start(token: String) {
        val changed = token != this.token
        this.token = token
        if (running && !changed) return
        running = true
        socket?.cancel()
        if (online) lost()
        connect()
    }

    fun stop() {
        running = false
        main.removeCallbacks(retry)
        socket?.close(1000, null)
        air.rest()
        lost()
    }

    private fun lost() {
        socket = null
        air.awake(false)
        if (online) {
            online = false
            onChange(false)
        }
    }

    private fun connect() {
        main.removeCallbacks(retry)
        if (!running || token.isEmpty()) return
        val places = air.places
        turn %= places.size + 1
        val wired = turn == 0
        base = if (wired) USB else "https://${places[turn - 1]}"
        client = if (wired) http else air.client(http)
        val request = Request.Builder().url("$base/phone").header("X-Maju", token).build()
        socket = client.newWebSocket(request, object : WebSocketListener() {
            override fun onOpen(webSocket: WebSocket, response: Response) = on(webSocket) {
                online = true
                air.rest()
                air.awake(!wired)
                onChange(true)
                send("hello", "version" to version)
            }

            override fun onMessage(webSocket: WebSocket, text: String) = on(webSocket) {
                try {
                    onMessage(JSONObject(text))
                } catch (_: JSONException) {
                    webSocket.cancel()
                }
            }

            override fun onMessage(webSocket: WebSocket, bytes: ByteString) = on(webSocket) { onSound(bytes.toByteArray()) }

            override fun onClosing(webSocket: WebSocket, code: Int, reason: String) {
                webSocket.close(1000, null)
            }

            override fun onClosed(webSocket: WebSocket, code: Int, reason: String) = again(webSocket)

            override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) = again(webSocket)
        })
    }

    private fun on(from: WebSocket, work: () -> Unit) {
        main.post { if (from === socket) work() }
    }

    private fun again(from: WebSocket) = on(from) {
        val was = online
        lost()
        // 끊기면 같은 길부터, 안 되면 다음 길로 간다. 한 바퀴를 다 돌아도 없으면 이름으로 찾는다.
        if (!was) turn++
        val around = !was && turn > air.places.size
        if (around) air.look()
        if (running) main.postDelayed(retry, if (was || around) 1000 else 60)
    }

    fun send(type: String, vararg values: Pair<String, Any?>) {
        if (!online) return
        val m = JSONObject().put("t", type)
        for ((k, v) in values) m.put(k, v)
        send(m)
    }

    internal fun send(message: JSONObject): Boolean {
        val s = socket ?: return false
        return online && s.queueSize() <= 64_000 && s.send(message.toString())
    }

    /** 사진처럼 큰 것. 밀려 있어도 버리지 않는다. */
    fun large(type: String, data: String) {
        if (online) socket?.send(JSONObject().put("t", type).put("data", data).toString())
    }

    private companion object {
        const val USB = "http://127.0.0.1:8420"
    }

    fun audio(bytes: ByteArray, size: Int) {
        if (online) socket?.send(bytes.toByteString(0, size))
    }
}
