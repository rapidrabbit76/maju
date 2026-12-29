package dev.yslee.maju

import android.os.Handler
import android.os.Looper

/** 취소한 촬영의 결과가 다음 요청에 섞이지 않게 한다. */
internal class PhotoRequest(private val shoot: ((String?) -> Unit) -> Unit, private val send: (String) -> Unit) {
    private val main = Handler(Looper.getMainLooper())
    private var pending: Runnable? = null
    val active get() = pending != null

    fun start() {
        if (active) return
        val request = object : Runnable {
            override fun run() = shoot { data ->
                main.post { if (pending === this) finish(data.orEmpty()) }
            }
        }
        pending = request
        main.postDelayed(request, 1000)
        main.postDelayed(::cancel, 10_000)
    }

    fun cancel() {
        if (active) finish("")
    }

    private fun finish(data: String) {
        main.removeCallbacksAndMessages(null)
        pending = null
        send(data)
    }
}
