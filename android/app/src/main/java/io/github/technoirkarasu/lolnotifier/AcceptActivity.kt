package io.github.technoirkarasu.lolnotifier

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.graphics.Color
import android.graphics.Typeface
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.VibrationEffect
import android.os.Vibrator
import android.os.VibratorManager
import android.view.Gravity
import android.view.WindowManager
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView

/**
 * マッチ成立時の全画面の承諾画面。
 * 画面の大部分が「承諾」ボタンで、押すとPCへ承諾を送る（自動では送らない）。
 */
class AcceptActivity : Activity() {
    private lateinit var titleView: TextView
    private lateinit var countdownView: TextView
    private lateinit var acceptButton: Button
    private lateinit var statusView: TextView

    private var token: String? = null
    private var deadline = 0L
    private var test = false
    private var sending = false
    private var sent = false
    private var finished = false

    private val handler = Handler(Looper.getMainLooper())
    private val listener: (MatchEvent) -> Unit = { onEvent(it) }
    private val tick = object : Runnable {
        override fun run() {
            updateCountdown()
            if (!finished) handler.postDelayed(this, 200)
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (Build.VERSION.SDK_INT >= 27) {
            setShowWhenLocked(true)
            setTurnScreenOn(true)
        } else {
            @Suppress("DEPRECATION")
            window.addFlags(
                WindowManager.LayoutParams.FLAG_SHOW_WHEN_LOCKED or WindowManager.LayoutParams.FLAG_TURN_SCREEN_ON,
            )
        }
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        buildUi()
        Events.add(listener)
        apply(intent)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        apply(intent)
    }

    override fun onDestroy() {
        Events.remove(listener)
        stopVibration()
        handler.removeCallbacksAndMessages(null)
        super.onDestroy()
    }

    private fun buildUi() {
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER_HORIZONTAL
            setBackgroundColor(Color.rgb(16, 18, 24))
            setPadding(dp(20), dp(40), dp(20), dp(24))
        }
        titleView = TextView(this).apply {
            setTextColor(Color.WHITE)
            textSize = 26f
            typeface = Typeface.DEFAULT_BOLD
            gravity = Gravity.CENTER
        }
        countdownView = TextView(this).apply {
            setTextColor(Color.rgb(255, 214, 102))
            textSize = 22f
            gravity = Gravity.CENTER
            setPadding(0, dp(8), 0, dp(16))
        }
        acceptButton = Button(this).apply {
            text = "承諾"
            textSize = 64f
            typeface = Typeface.DEFAULT_BOLD
            setTextColor(Color.WHITE)
            background = rounded(COLOR_ACCEPT, 28)
            isAllCaps = false
            setOnClickListener { press() }
        }
        statusView = TextView(this).apply {
            setTextColor(Color.rgb(200, 200, 200))
            textSize = 16f
            gravity = Gravity.CENTER
            setPadding(0, dp(16), 0, dp(8))
        }
        val close = Button(this).apply {
            text = "閉じる"
            textSize = 16f
            setTextColor(Color.rgb(200, 200, 200))
            background = rounded(Color.rgb(48, 52, 62), 12)
            isAllCaps = false
            setOnClickListener { finish() }
        }
        root.addView(titleView)
        root.addView(countdownView)
        root.addView(acceptButton, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f))
        root.addView(statusView)
        root.addView(close, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, dp(52)))
        setContentView(root)
    }

    private fun apply(intent: Intent) {
        val newToken = intent.getStringExtra(EXTRA_TOKEN) ?: run { finish(); return }
        deadline = intent.getLongExtra(EXTRA_DEADLINE, System.currentTimeMillis() + NtfyParser.READY_CHECK_MILLIS)
        test = intent.getBooleanExtra(EXTRA_TEST, false)
        titleView.text = intent.getStringExtra(EXTRA_TITLE) ?: "マッチが見つかりました"
        if (newToken != token) {
            // 新しいマッチ（同じマッチの再通知なら、送信中の状態はそのまま）
            token = newToken
            sending = false
            sent = false
            finished = false
            acceptButton.isEnabled = true
            acceptButton.text = "承諾"
            acceptButton.background = rounded(COLOR_ACCEPT, 28)
            statusView.text = if (test) "テスト表示です。押してもPCには送りません" else "押すとPCで承諾します"
        }
        if (!sent && !sending) startVibration()
        handler.removeCallbacks(tick)
        handler.post(tick)
    }

    private fun press() {
        val currentToken = token ?: return
        if (sending || sent || finished) return
        stopVibration()
        if (test) {
            acceptButton.text = "OK"
            statusView.text = "テストなので送信していません"
            finishLater(1500)
            return
        }
        sending = true
        acceptButton.isEnabled = false
        acceptButton.text = "送信中…"
        Alerts.cancelMatch(this)
        val settings = AppSettings(this)
        Http.postAccept(settings.server, settings.replyTopic, currentToken) { ok, millis, error ->
            runOnUiThread {
                if (currentToken != token || finished) return@runOnUiThread
                sending = false
                if (ok) {
                    sent = true
                    acceptButton.text = "送信しました"
                    acceptButton.background = rounded(COLOR_SENT, 28)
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
        if (finished) return
        when (event.kind) {
            Kind.ACCEPTED -> {
                finished = true
                stopVibration()
                acceptButton.isEnabled = false
                acceptButton.text = "承諾しました ✓"
                acceptButton.background = rounded(COLOR_SENT, 28)
                countdownView.text = ""
                statusView.text = event.message
                finishLater(1500)
            }
            Kind.MISSED -> {
                finished = true
                stopVibration()
                acceptButton.isEnabled = false
                acceptButton.text = "時間切れ"
                acceptButton.background = rounded(Color.rgb(90, 90, 90), 28)
                countdownView.text = ""
                statusView.text = event.message
                finishLater(2500)
            }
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
        if (!sent && !sending) {
            finished = true
            stopVibration()
            acceptButton.isEnabled = false
            acceptButton.background = rounded(Color.rgb(90, 90, 90), 28)
            finishLater(2500)
        }
    }

    private fun finishLater(millis: Long) {
        handler.postDelayed({ finish() }, millis)
    }

    private fun vibrator(): Vibrator? = if (Build.VERSION.SDK_INT >= 31) {
        getSystemService(VibratorManager::class.java)?.defaultVibrator
    } else {
        @Suppress("DEPRECATION")
        getSystemService(Vibrator::class.java)
    }

    private fun startVibration() {
        // 押すか締め切りまで、ブッ・ブッと震え続ける
        vibrator()?.vibrate(VibrationEffect.createWaveform(longArrayOf(0, 500, 250), 1))
    }

    private fun stopVibration() {
        vibrator()?.cancel()
    }

    companion object {
        private const val EXTRA_TOKEN = "token"
        private const val EXTRA_TITLE = "title"
        private const val EXTRA_DEADLINE = "deadline"
        private const val EXTRA_TEST = "test"
        private val COLOR_ACCEPT = Color.rgb(30, 158, 87)
        private val COLOR_SENT = Color.rgb(36, 99, 168)

        fun intent(context: Context, token: String, title: String, deadline: Long, test: Boolean = false): Intent =
            Intent(context, AcceptActivity::class.java)
                .putExtra(EXTRA_TOKEN, token)
                .putExtra(EXTRA_TITLE, title)
                .putExtra(EXTRA_DEADLINE, deadline)
                .putExtra(EXTRA_TEST, test)
                .addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP)
    }
}
