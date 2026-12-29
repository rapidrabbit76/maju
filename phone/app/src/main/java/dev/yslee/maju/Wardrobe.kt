package dev.yslee.maju

import android.content.Context
import java.io.File
import java.io.IOException
import java.util.concurrent.Executors
import okhttp3.OkHttpClient
import okhttp3.Request

internal fun isFacePack(id: String) = id.matches(Regex("pack-[0-9a-f]{10}"))

/** 그림 얼굴 꾸러미를 Mac에서 받아 두고 꺼내 준다. 이름이 내용에서 나온 것이라 한 번 받으면 다시 받지 않는다. */
internal class Wardrobe(context: Context, private val onReady: (PackFace) -> Unit) {
    private val folder = File(context.filesDir, "faces").apply { mkdirs() }
    private val worker = Executors.newSingleThreadExecutor()
    /** 지금 쓰려는 얼굴. 받는 동안 다른 얼굴로 바꾸면 늦게 온 것은 버린다. */
    @Volatile var wanted = ""
    private var worn = ""

    fun fetch(id: String, token: String, base: String, client: OkHttpClient) = worker.execute {
        if (id != wanted || id == worn) return@execute
        val file = File(folder, "$id.zip")
        try {
            if (!file.exists()) {
                client.newCall(Request.Builder().url("$base/face/$id").header("X-Maju", token).build()).execute().use {
                    if (!it.isSuccessful) return@execute
                    val part = File(folder, "$id.part")
                    part.outputStream().use { out -> it.body.byteStream().copyTo(out) }
                    part.renameTo(file)
                }
                folder.listFiles()?.sortedByDescending { it.lastModified() }?.drop(6)?.forEach { it.delete() }
            }
            val face = file.inputStream().use { PackFace.read(it) }
            if (id == wanted) {
                worn = id
                onReady(face)
            }
        } catch (_: IOException) {
            file.delete()
        } catch (_: RuntimeException) {
            file.delete()
        }
    }

    fun forget() {
        worn = ""
    }
}
