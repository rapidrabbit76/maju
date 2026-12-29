package dev.yslee.maju

import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageInstaller
import android.content.pm.PackageInfo
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.content.ContextCompat
import java.io.File
import java.io.IOException
import okhttp3.Call
import okhttp3.Callback
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response

internal fun isUpdate(installed: PackageInfo, candidate: PackageInfo?): Boolean {
    if (candidate == null || candidate.packageName != installed.packageName || candidate.longVersionCode <= installed.longVersionCode) return false
    val trusted = installed.signingInfo?.apkContentsSigners?.toSet().orEmpty()
    return trusted.isNotEmpty() && candidate.signingInfo?.apkContentsSigners?.toSet() == trusted
}

/** Mac 서버에서 새 앱을 받아 설치 화면을 띄운다. 설치할지는 사람이 누른다. */
class Updater(private val context: Context, private val onNote: (String) -> Unit) {
    private val receiver = object : BroadcastReceiver() {
        override fun onReceive(c: Context, i: Intent) {
            when (i.getIntExtra(PackageInstaller.EXTRA_STATUS, -99)) {
                PackageInstaller.STATUS_PENDING_USER_ACTION -> {
                    @Suppress("DEPRECATION")
                    val ask = i.getParcelableExtra<Intent>(Intent.EXTRA_INTENT) ?: return
                    context.startActivity(ask.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                }
                PackageInstaller.STATUS_SUCCESS -> {}
                else -> onNote(context.getString(R.string.install_failed, i.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE) ?: context.getString(R.string.cancelled)))
            }
        }
    }

    fun open() {
        ContextCompat.registerReceiver(context, receiver, IntentFilter(ACTION), ContextCompat.RECEIVER_NOT_EXPORTED)
    }

    fun close() = context.unregisterReceiver(receiver)

    fun install(token: String, base: String, client: OkHttpClient) {
        onNote(context.getString(R.string.downloading))
        val request = Request.Builder().url("$base/app.apk").header("X-Maju", token).build()
        client.newCall(request).enqueue(object : Callback {
            override fun onFailure(call: Call, e: IOException) = onNote(context.getString(R.string.download_failed))

            override fun onResponse(call: Call, response: Response) = response.use {
                val size = it.body.contentLength()
                if (it.code != 200 || size !in 1..MAX_APK_BYTES) return onNote(context.getString(R.string.download_failed))
                try {
                    val apk = File.createTempFile("maju-", ".apk", context.cacheDir)
                    val valid: Boolean
                    try {
                        val written = apk.outputStream().use { out -> it.body.byteStream().copyTo(out) }
                        valid = written == size && verified(apk)
                        if (valid) write(apk)
                    } finally {
                        apk.delete()
                    }
                    onNote(if (valid) "" else context.getString(R.string.download_failed))
                } catch (e: IOException) {
                    onNote(context.getString(R.string.save_failed))
                } catch (e: SecurityException) {
                    onNote(context.getString(R.string.save_failed))
                }
            }
        })
    }

    @Suppress("DEPRECATION")
    private fun verified(apk: File): Boolean {
        val pm = context.packageManager
        val flags = PackageManager.GET_SIGNING_CERTIFICATES
        return isUpdate(pm.getPackageInfo(context.packageName, flags), pm.getPackageArchiveInfo(apk.absolutePath, flags))
    }

    private fun write(apk: File) {
        val installer = context.packageManager.packageInstaller
        val params = PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL)
        params.setAppPackageName(context.packageName)
        if (Build.VERSION.SDK_INT >= 31) params.setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_REQUIRED)
        val id = installer.createSession(params)
        var committed = false
        try {
            installer.openSession(id).use { session ->
                session.openWrite("app", 0, apk.length()).use { out ->
                    apk.inputStream().use { it.copyTo(out) }
                    session.fsync(out)
                }
                val flags = PendingIntent.FLAG_UPDATE_CURRENT or if (Build.VERSION.SDK_INT >= 31) PendingIntent.FLAG_MUTABLE else 0
                val back = PendingIntent.getBroadcast(context, id, Intent(ACTION).setPackage(context.packageName), flags)
                session.commit(back.intentSender)
                committed = true
            }
        } finally {
            if (!committed) installer.abandonSession(id)
        }
    }

    private companion object {
        const val ACTION = "dev.yslee.maju.INSTALL"
        const val MAX_APK_BYTES = 128L * 1024 * 1024
    }
}
