package io.github.technoirkarasu.lolnotifier

import android.app.KeyguardManager
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.PowerManager
import okhttp3.Call
import okhttp3.Request
import java.io.IOException

/**
 * ntfy のトピックを待ち受け続けるサービス。
 * マッチ成立が届いたら、全画面の承諾画面と通知を出す。
 */
class ListenerService : Service() {
    @Volatile
    private var running = false

    @Volatile
    private var call: Call? = null

    private val main = Handler(Looper.getMainLooper())

    override fun onBind(intent: Intent?): IBinder? = null

    /** 画面がついていてロックが外れている（スマホを使っている最中）か。 */
    private fun isInUse(): Boolean {
        val power = getSystemService(PowerManager::class.java)
        val keyguard = getSystemService(KeyguardManager::class.java)
        return power.isInteractive && !keyguard.isKeyguardLocked
    }

    /** 全画面表示が出ないときに考えられる理由（頼んだ時点でわかるもの）。 */
    private fun fullScreenHint(): String = when {
        !Readiness.fullScreenReady(this) -> "ロック中の全画面表示が許可されていません"
        Readiness.matchChannelLowered(this) -> "「マッチ成立」の通知の設定が下げられています"
        Readiness.silencedNow(this) -> "サイレントやおやすみ時間のモードが働いていました"
        else -> ""
    }

    override fun onCreate() {
        super.onCreate()
        Alerts.createChannels(this)
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val notification = Alerts.serviceNotification(this, "PCからの通知を待ち受けています")
        if (Build.VERSION.SDK_INT >= 34) {
            startForeground(Alerts.ID_SERVICE, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
        } else {
            startForeground(Alerts.ID_SERVICE, notification)
        }
        if (!running) {
            running = true
            Thread(::loop, "ntfy-listener").start()
        }
        return START_STICKY
    }

    override fun onDestroy() {
        running = false
        call?.cancel()
        Events.connected = false
        super.onDestroy()
    }

    private fun loop() {
        var backoff = 1000L
        while (running) {
            val settings = AppSettings(this)
            try {
                val request = Request.Builder().url("${settings.server}/${settings.topic}/json").build()
                val current = Http.streamClient.newCall(request)
                call = current
                current.execute().use { response ->
                    if (!response.isSuccessful) throw IOException("HTTP ${response.code}")
                    Events.connected = true
                    backoff = 1000L
                    val source = response.body!!.source()
                    while (running) {
                        val line = source.readUtf8Line() ?: break
                        NtfyParser.parse(line)?.let { handle(it) }
                    }
                }
            } catch (e: IOException) {
                // つなぎ直す
            } catch (e: IllegalArgumentException) {
                // サーバーのURLが不正。少し待ってから設定を読み直す
            }
            Events.connected = false
            if (!running) break
            try {
                Thread.sleep(backoff)
            } catch (e: InterruptedException) {
                break
            }
            backoff = (backoff * 2).coerceAtMost(30_000L)
        }
    }

    private fun handle(event: MatchEvent) {
        val now = System.currentTimeMillis()
        when (event.kind) {
            Kind.READY_CHECK -> {
                if (!NtfyParser.isFresh(event, now / 1000)) return
                val token = event.token ?: return
                Http.prewarm(AppSettings(this).server)
                val deadline = NtfyParser.deadlineMillis(event, now)
                val log = ShowLog(this)
                if (isInUse() && !AppSettings(this).fullScreenWhileInUse) {
                    // 使用中で「バナー」を選んでいる: 上から出る通知だけ
                    log.record(ShowLog.Mode.BANNER_CHOSEN, token, shown = true)
                    Alerts.showMatch(this, event, deadline)
                } else if (isInUse()) {
                    // 使用中: ほかのアプリの上に画面いっぱいの承諾画面を出す。出せなければ通知（上から出るバナー）
                    main.post {
                        val failure = OverlayAlert.show(this, token, event.title, deadline)
                        if (failure == null) {
                            log.record(ShowLog.Mode.OVERLAY, token, shown = true)
                        } else {
                            log.record(ShowLog.Mode.OVERLAY_FAILED, token, shown = false, detail = failure)
                            Alerts.showMatch(this, event, deadline)
                        }
                    }
                } else {
                    // ロック中・画面オフ: 通知の全画面表示で承諾画面を出す。開いたかは AcceptActivity が記録する
                    log.record(ShowLog.Mode.FULL_SCREEN, token, shown = false, detail = fullScreenHint())
                    Alerts.showMatch(this, event, deadline)
                }
                Events.post(event)
            }
            Kind.ACCEPTED, Kind.MISSED -> {
                Alerts.cancelMatch(this)
                Alerts.showInfo(this, event.title, event.message)
                Events.post(event)
            }
            Kind.OTHER -> Alerts.showInfo(this, event.title, event.message)
        }
    }

    companion object {
        fun start(context: Context) {
            context.startForegroundService(Intent(context, ListenerService::class.java))
        }

        fun stop(context: Context) {
            context.stopService(Intent(context, ListenerService::class.java))
        }
    }
}
