package io.github.technoirkarasu.lolnotifier

import android.content.Context
import android.graphics.Color
import android.graphics.Typeface
import android.media.AudioAttributes
import android.media.Ringtone
import android.media.RingtoneManager
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.VibrationEffect
import android.os.Vibrator
import android.os.VibratorManager
import android.view.Gravity
import android.view.View
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView

/**
 * 画面いっぱいの承諾画面の中身。
 * ロック中は AcceptActivity、スマホを使っている最中は OverlayAlert（ほかのアプリの上の窓）がこれを表示する。
 * 押したときだけPCへ承諾を送る（自動では送らない）。
 */
class AcceptPanel(private val context: Context, private val onClose: () -> Unit) {
    val view: View

    private val titleView: TextView
    private val countdownView: TextView
    private val acceptButton: Button
    private val statusView: TextView

    private var token: String? = null
    private var deadline = 0L
    private var test = false
    private var sending = false
    private var sent = false
    private var finished = false
    private var closed = false
    private var ringtone: Ringtone? = null

    private val handler = Handler(Looper.getMainLooper())
    private val listener: (MatchEvent) -> Unit = { onEvent(it) }
    private val tick = object : Runnable {
        override fun run() {
            updateCountdown()
            if (!finished) handler.postDelayed(this, 200)
        }
    }

    init {
        val root = LinearLayout(context).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER_HORIZONTAL
            setBackgroundColor(Color.rgb(16, 18, 24))
            setPadding(context.dp(16), context.dp(40), context.dp(16), context.dp(24))
        }
        titleView = TextView(context).apply {
            setTextColor(Color.WHITE)
            textSize = 26f
            typeface = Typeface.DEFAULT_BOLD
            gravity = Gravity.CENTER
        }
        countdownView = TextView(context).apply {
            setTextColor(Color.rgb(255, 214, 102))
            textSize = 22f
            gravity = Gravity.CENTER
            setPadding(0, context.dp(8), 0, context.dp(12))
        }
        acceptButton = Button(context).apply {
            text = "承諾"
            textSize = 72f
            typeface = Typeface.DEFAULT_BOLD
            setTextColor(Color.WHITE)
            background = context.rounded(COLOR_ACCEPT, 32)
            isAllCaps = false
            setOnClickListener { press() }
        }
        statusView = TextView(context).apply {
            setTextColor(Color.rgb(200, 200, 200))
            textSize = 16f
            gravity = Gravity.CENTER
            setPadding(0, context.dp(12), 0, context.dp(8))
        }
        val close = Button(context).apply {
            text = "閉じる"
            textSize = 15f
            setTextColor(Color.rgb(200, 200, 200))
            background = context.rounded(Color.rgb(48, 52, 62), 12)
            isAllCaps = false
            setOnClickListener { close() }
        }
        root.addView(titleView)
        root.addView(countdownView)
        root.addView(acceptButton, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f))
        root.addView(statusView)
        root.addView(close, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, context.dp(44)))
        view = root
        Events.add(listener)
    }

    /** 表示する（同じマッチの再通知なら、送信中の状態はそのままでもう一度知らせる）。 */
    fun show(newToken: String, title: String, newDeadline: Long, isTest: Boolean, withSound: Boolean) {
        deadline = newDeadline
        test = isTest
        titleView.text = title
        if (newToken != token) {
            token = newToken
            sending = false
            sent = false
            finished = false
            acceptButton.isEnabled = true
            acceptButton.text = "承諾"
            acceptButton.background = context.rounded(COLOR_ACCEPT, 32)
            statusView.text = if (test) "テスト表示です。押してもPCには送りません" else "押すとPCで承諾します"
        }
        if (!sent && !sending) {
            startVibration()
            if (withSound) playSound()
        }
        handler.removeCallbacks(tick)
        handler.post(tick)
    }

    /** 画面を閉じるときに必ず呼ぶ。 */
    fun destroy() {
        closed = true
        Events.remove(listener)
        stopAlerting()
        handler.removeCallbacksAndMessages(null)
    }

    private fun close() {
        if (closed) return
        onClose()
    }

    private fun press() {
        val currentToken = token ?: return
        if (sending || sent || finished) return
        stopAlerting()
        if (test) {
            acceptButton.text = "OK"
            statusView.text = "テストなので送信していません"
            closeLater(1200)
            return
        }
        sending = true
        acceptButton.isEnabled = false
        acceptButton.text = "送信中…"
        Alerts.cancelMatch(context)
        val settings = AppSettings(context)
        Http.postAccept(settings.server, settings.replyTopic, currentToken) { ok, millis, error ->
            handler.post {
                if (closed || currentToken != token || finished) return@post
                sending = false
                if (ok) {
                    sent = true
                    acceptButton.text = "送信しました"
                    acceptButton.background = context.rounded(COLOR_SENT, 32)
                    statusView.text = "送信 %.2f 秒。PCの承諾を待っています".format(millis / 1000.0)
                } else {
                    acceptButton.isEnabled = true
                    acceptButton.text = "承諾"
                    statusView.text = "送れませんでした（$error）。もう一度押してください"
                }
            }
        }
    }

    private fun onEvent(event: MatchEvent) {
        if (finished || closed) return
        when (event.kind) {
            Kind.ACCEPTED -> end("承諾しました ✓", COLOR_SENT, event.message, 1500)
            Kind.MISSED -> end("時間切れ", COLOR_OFF, event.message, 2500)
            else -> {}
        }
    }

    private fun updateCountdown() {
        if (finished) return
        val left = deadline - System.currentTimeMillis()
        if (left > 0) {
            countdownView.text = "残り ${(left + 999) / 1000} 秒"
            return
        }
        countdownView.text = "締め切りました"
        if (!sent && !sending) end("承諾", COLOR_OFF, statusView.text.toString(), 2500)
    }

    private fun end(label: String, color: Int, status: String, closeAfter: Long) {
        finished = true
        stopAlerting()
        acceptButton.isEnabled = false
        acceptButton.text = label
        acceptButton.background = context.rounded(color, 32)
        if (label != "承諾") countdownView.text = ""
        statusView.text = status
        closeLater(closeAfter)
    }

    private fun closeLater(millis: Long) {
        handler.postDelayed({ close() }, millis)
    }

    private fun vibrator(): Vibrator? = if (Build.VERSION.SDK_INT >= 31) {
        context.getSystemService(VibratorManager::class.java)?.defaultVibrator
    } else {
        @Suppress("DEPRECATION")
        context.getSystemService(Vibrator::class.java)
    }

    private fun startVibration() {
        // 押すか締め切りまで、ブッ・ブッと震え続ける
        vibrator()?.vibrate(VibrationEffect.createWaveform(longArrayOf(0, 500, 250), 1))
    }

    private fun playSound() {
        val uri = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_NOTIFICATION) ?: return
        ringtone?.stop()
        ringtone = RingtoneManager.getRingtone(context, uri)?.apply {
            audioAttributes = AudioAttributes.Builder()
                .setUsage(AudioAttributes.USAGE_NOTIFICATION_EVENT)
                .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                .build()
            play()
        }
    }

    private fun stopAlerting() {
        vibrator()?.cancel()
        ringtone?.stop()
        ringtone = null
    }

    companion object {
        private val COLOR_ACCEPT = Color.rgb(30, 158, 87)
        private val COLOR_SENT = Color.rgb(36, 99, 168)
        private val COLOR_OFF = Color.rgb(90, 90, 90)
    }
}
