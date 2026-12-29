package dev.yslee.maju

import android.annotation.SuppressLint
import android.content.Context
import android.net.InetAddresses
import android.net.nsd.NsdManager
import android.net.nsd.NsdServiceInfo
import android.net.wifi.WifiManager
import java.security.MessageDigest
import java.security.SecureRandom
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import javax.net.ssl.SSLContext
import javax.net.ssl.X509TrustManager
import okhttp3.OkHttpClient
import org.json.JSONArray
import org.json.JSONObject

/** 선 없이 Mac에 붙는 길. USB로 이어져 있을 때 받은 인증서 지문과 맞는 Mac에만 붙는다. */
class Air(context: Context) {
    private val store = context.getSharedPreferences("air", Context.MODE_PRIVATE)
    private val nsd = context.getSystemService(NsdManager::class.java)
    private val lock = context.getSystemService(WifiManager::class.java).createWifiLock(WifiManager.WIFI_MODE_FULL_LOW_LATENCY, "maju:air").apply { setReferenceCounted(false) }
    private var search: NsdManager.DiscoveryListener? = null
    @Volatile private var pin = store.getString("pin", "")!!
    private var port = store.getInt("port", 0)
    @Volatile private var hosts = JSONArray(store.getString("hosts", "[]")).let { a -> List(a.length()) { a.getString(it) } }

    val places get() = if (pin.isEmpty()) listOf() else hosts.map { "$it:$port" }

    @Synchronized fun forget() {
        rest()
        pin = ""
        hosts = emptyList()
        port = 0
        store.edit().clear().apply()
    }

    @Synchronized fun learn(m: JSONObject) {
        if (!m.getBoolean("on")) return forget()
        val list = m.getJSONArray("hosts")
        val next = m.getString("pin")
        val number = m.getInt("port")
        if (!next.matches(Regex("[0-9a-f]{64}")) || number !in 1..65535) return
        pin = next
        port = number
        hosts = List(list.length()) { list.getString(it) }.filter { it.isNotEmpty() && ':' !in it && InetAddresses.isNumericAddress(it) }
        save()
    }

    private fun save() = store.edit().putString("pin", pin).putInt("port", port).putString("hosts", JSONArray(hosts).toString()).apply()

    /** 이 지문을 가진 인증서만 믿는다. 이름은 주소가 바뀔 수 있어 보지 않는다. */
    @SuppressLint("CustomX509TrustManager", "BadHostnameVerifier")
    fun client(from: OkHttpClient): OkHttpClient {
        val wanted = pin
        val trust = object : X509TrustManager {
            override fun checkClientTrusted(chain: Array<X509Certificate>, type: String) = throw CertificateException()
            override fun checkServerTrusted(chain: Array<X509Certificate>, type: String) {
                val got = MessageDigest.getInstance("SHA-256").digest(chain[0].encoded).joinToString("") { "%02x".format(it) }
                if (wanted.isEmpty() || got != wanted) throw CertificateException("처음 보는 Mac")
            }
            override fun getAcceptedIssuers() = arrayOf<X509Certificate>()
        }
        val ssl = SSLContext.getInstance("TLS").apply { init(null, arrayOf(trust), SecureRandom()) }
        return from.newBuilder().sslSocketFactory(ssl.socketFactory, trust).hostnameVerifier { _, _ -> true }.build()
    }

    /** 아는 주소가 모두 안 되면 같은 Wi-Fi에서 이름으로 찾는다. */
    fun look() {
        if (pin.isEmpty() || search != null) return
        search = object : NsdManager.DiscoveryListener {
            override fun onServiceFound(found: NsdServiceInfo) {
                @Suppress("DEPRECATION")
                nsd.resolveService(found, object : NsdManager.ResolveListener {
                    override fun onServiceResolved(info: NsdServiceInfo) = synchronized(this@Air) {
                        val mark = info.attributes["pin"]?.toString(Charsets.UTF_8) ?: return
                        val host = info.host?.hostAddress ?: return
                        if (!pin.startsWith(mark) || mark.length < 16 || host.contains(':') || host in hosts || info.port !in 1..65535) return
                        port = info.port
                        hosts = (listOf(host) + hosts).take(4)
                        save()
                    }
                    override fun onResolveFailed(info: NsdServiceInfo, code: Int) {}
                })
            }
            override fun onServiceLost(info: NsdServiceInfo) {}
            override fun onDiscoveryStarted(type: String) {}
            override fun onDiscoveryStopped(type: String) {}
            override fun onStartDiscoveryFailed(type: String, code: Int) { search = null }
            override fun onStopDiscoveryFailed(type: String, code: Int) {}
        }
        nsd.discoverServices("_maju._tcp", NsdManager.PROTOCOL_DNS_SD, search)
    }

    fun rest() {
        search?.let { runCatching { nsd.stopServiceDiscovery(it) } }
        search = null
    }

    /** 절전 때문에 고개가 늦게 따라오지 않게 한다. */
    fun awake(on: Boolean) = if (on) lock.acquire() else lock.release()
}
