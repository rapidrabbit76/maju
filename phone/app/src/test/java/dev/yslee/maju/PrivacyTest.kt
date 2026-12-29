package dev.yslee.maju

import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.ApplicationInfo
import android.content.pm.PackageInfo
import android.content.pm.Signature
import android.content.pm.SigningInfo
import android.os.Build
import android.os.Looper
import java.net.Proxy
import java.time.Duration
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import okhttp3.Protocol
import okhttp3.Response
import okhttp3.ResponseBody.Companion.toResponseBody
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.xmlpull.v1.XmlPullParser

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34])
class PrivacyTest {
    private val app = RuntimeEnvironment.getApplication()
    private val pairing = ComponentName(app.packageName, "${app.packageName}.MainActivity")
    private val air = Air(app)
    private val link = Link(1, air, {}, {}, {})

    @Test fun pairingRequiresShellPermissionButLauncherRemainsPublic() {
        val pm = app.packageManager
        val launcher = pm.getLaunchIntentForPackage(app.packageName)!!.component!!
        assertNull(pm.getActivityInfo(launcher, 0).permission)
        assertEquals("android.permission.DUMP", pm.getActivityInfo(pairing, 0).permission)
        assertEquals("android.permission.DUMP", pm.getActivityInfo(ComponentName(app, ObserverActivity::class.java), 0).permission)
        assertEquals(0, app.applicationInfo.flags and ApplicationInfo.FLAG_ALLOW_BACKUP)
    }

    @Test fun preferencesExcludedFromBothCloudAndDeviceMigration() {
        val excluded = mutableSetOf<String>()
        app.resources.getXml(R.xml.data_extraction_rules).use { xml ->
            var section = ""
            while (xml.next() != XmlPullParser.END_DOCUMENT) {
                if (xml.eventType != XmlPullParser.START_TAG) continue
                if (xml.depth == 2) section = xml.name
                if (xml.name == "exclude" && xml.getAttributeValue(null, "domain") == "sharedpref" &&
                    xml.getAttributeValue(null, "path") == ".") excluded += section
            }
        }
        assertEquals(setOf("cloud-backup", "device-transfer"), excluded)
    }

    @Test fun cleartextIsDeniedExceptForTheUsbLoopback() {
        var deniedByDefault = false
        val exceptions = mutableListOf<String>()
        app.resources.getXml(R.xml.network).use { xml ->
            var allowed = false
            while (xml.next() != XmlPullParser.END_DOCUMENT) {
                if (xml.eventType != XmlPullParser.START_TAG) continue
                when (xml.name) {
                    "base-config" -> deniedByDefault = xml.getAttributeValue(null, "cleartextTrafficPermitted") == "false"
                    "domain-config" -> allowed = xml.getAttributeValue(null, "cleartextTrafficPermitted") == "true"
                    "domain" -> if (allowed) {
                        assertEquals("false", xml.getAttributeValue(null, "includeSubdomains"))
                        exceptions += xml.nextText()
                    }
                }
            }
        }
        assertTrue(deniedByDefault)
        assertEquals(listOf("127.0.0.1"), exceptions)
    }

    @Test fun linkDoesNotForwardCredentialsToProxiesOrRedirects() {
        for (client in listOf(link.client, air.client(link.client))) {
            assertFalse(client.followRedirects)
            assertEquals(Proxy.NO_PROXY, client.proxy)
        }
    }

    @Config(sdk = [29, 34])
    @Test fun installerCallbackIsPrivateOnAllSupportedVersions() {
        if (Build.VERSION.SDK_INT < 33) shadowOf(app).grantPermissions("${app.packageName}.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION")
        val updater = Updater(app) {}
        updater.open()
        try {
            val registration = shadowOf(app).registeredReceivers.single { it.intentFilter.hasAction("dev.yslee.maju.INSTALL") }
            if (Build.VERSION.SDK_INT >= 33) {
                assertTrue(registration.flags and Context.RECEIVER_NOT_EXPORTED != 0)
            } else {
                assertEquals("${app.packageName}.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION", registration.broadcastPermission)
            }
        } finally {
            updater.close()
        }
    }

    @Test fun onlyFreshShellPairingIntentsCanChangeTheStoredToken() {
        val token = "a".repeat(32)
        val public = Intent(app, MainActivity::class.java).putExtra("token", token)
        assertNull(public.takePairingToken(app.packageName))
        assertFalse(public.hasExtra("token"))
        val launch = Intent().setComponent(pairing).putExtra("token", token)
        assertNull(Intent(launch).addFlags(Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY).takePairingToken(app.packageName))
        assertNull(Intent(launch).putExtra("token", token.drop(1)).takePairingToken(app.packageName))
        assertEquals(token, launch.takePairingToken(app.packageName))
        assertNull(launch.takePairingToken(app.packageName))
    }

    @Test fun updateMustBeNewerAndHaveExactlyTheInstalledPackageAndSigners() {
        fun apk(version: Long, vararg keys: Int) = PackageInfo().apply {
            packageName = app.packageName
            longVersionCode = version
            signingInfo = SigningInfo().also { info -> shadowOf(info).setSignatures(keys.map { Signature(byteArrayOf(it.toByte())) }.toTypedArray()) }
        }
        val installed = apk(21, 1)
        assertTrue(isUpdate(installed, apk(22, 1)))
        assertFalse(isUpdate(installed, apk(22, 1).apply { packageName = "other" }))
        assertFalse(isUpdate(installed, apk(22, 2)))
        assertFalse(isUpdate(installed, apk(22, 1, 2)))
        assertFalse(isUpdate(installed, apk(22)))
        assertFalse(isUpdate(installed, null))
        assertFalse(isUpdate(installed, apk(21, 1)))
        assertFalse(isUpdate(installed, apk(20, 1)))
    }

    @Test fun invalidDownloadIsDiscardedBeforeCreatingInstallSession() {
        val client = link.client.newBuilder().addInterceptor { chain ->
            Response.Builder().request(chain.request()).protocol(Protocol.HTTP_1_1)
                .code(200).message("OK").body("invalid archive".toResponseBody()).build()
        }.build()
        val failure = CountDownLatch(1)
        val updater = Updater(app) { if (it == app.getString(R.string.download_failed)) failure.countDown() }
        updater.install("a".repeat(32), link.base, client)
        assertTrue(failure.await(5, TimeUnit.SECONDS))
        assertTrue(app.packageManager.packageInstaller.mySessions.isEmpty())
        assertFalse(app.cacheDir.listFiles().orEmpty().any { it.extension == "apk" })
    }

    @Test fun stopDisarmsAutomaticAndDelayedListening() {
        val ear = Ear(link, { _, _ -> }, {})
        ear.allowed = true
        ear.stop()
        assertFalse(ear.allowed)
        ear.auto = true
        ear.startle = 10f
        ear.barge = true
        ear.stop()
        assertFalse(ear.auto)
        assertFalse(ear.barge)
        assertEquals(0f, ear.startle, 0f)
        ear.listen()
        assertFalse(ear.listening)
    }

    @Test fun forgettingWirelessPairingClearsSavedAddresses() {
        air.learn(JSONObject().put("on", true).put("pin", "a".repeat(64)).put("port", 8421)
            .put("hosts", JSONArray().put("192.0.2.1").put("192.0.2.2/path").put("")))
        assertEquals(listOf("192.0.2.1:8421"), air.places)
        air.forget()
        assertTrue(air.places.isEmpty())
        assertTrue(Air(app).places.isEmpty())
    }

    @Test fun photoCancellationAlsoDropsDelayedOrInFlightResponses() {
        val results = mutableListOf<String>()
        val callbacks = mutableListOf<(String?) -> Unit>()
        val photo = PhotoRequest({ callbacks.add(it) }, { results.add(it) })
        fun advance(ms: Long) = shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(ms))
        photo.start()
        advance(500)
        photo.cancel()
        photo.start()
        advance(500)
        assertTrue(callbacks.isEmpty())
        advance(500)
        assertEquals(1, callbacks.size)
        photo.cancel()
        photo.start()
        callbacks.first()("stale")
        advance(1000)
        callbacks.last()("fresh")
        advance(1)
        assertEquals(listOf("", "", "fresh"), results)
    }

    @Test fun duplicatePhotoRequestsCannotSkipTheCountdownOrOutliveTheTimeout() {
        var shots = 0
        val results = mutableListOf<String>()
        val photo = PhotoRequest({ shots++ }, { results.add(it) })
        photo.start()
        photo.start()
        shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(999))
        assertEquals(0, shots)
        shadowOf(Looper.getMainLooper()).idleFor(Duration.ofSeconds(10))
        assertEquals(1, shots)
        assertEquals(listOf(""), results)
        assertFalse(photo.active)
    }

    @Test fun facePackIdentifierCannotEscapeTheCacheOrRequestPath() {
        assertTrue(isFacePack("pack-012345abcd"))
        for (id in listOf("pack-../escape", "pack-012345abcd/../../file", "pack-012345abcd?other", "pack-123")) {
            assertFalse(isFacePack(id))
        }
    }
}
