package io.github.technoirkarasu.lolnotifier

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.view.WindowManager

/** ロック中に出る全画面の承諾画面（通知の全画面表示から開く）。中身は AcceptPanel。 */
class AcceptActivity : Activity() {
    private lateinit var panel: AcceptPanel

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
        panel = AcceptPanel(this) { finish() }
        setContentView(panel.view)
        apply(intent)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        apply(intent)
    }

    override fun onDestroy() {
        panel.destroy()
        super.onDestroy()
    }

    private fun apply(intent: Intent) {
        val token = intent.getStringExtra(EXTRA_TOKEN) ?: run { finish(); return }
        if (!intent.getBooleanExtra(EXTRA_TEST, false)) ShowLog(this).markShown(token)
        panel.show(
            token,
            intent.getStringExtra(EXTRA_TITLE) ?: "マッチが見つかりました",
            intent.getLongExtra(EXTRA_DEADLINE, System.currentTimeMillis() + NtfyParser.READY_CHECK_MILLIS),
            intent.getBooleanExtra(EXTRA_TEST, false),
            // ロック中は通知チャンネルの音が鳴るので、ここでは鳴らさない
            withSound = false,
        )
    }

    companion object {
        private const val EXTRA_TOKEN = "token"
        private const val EXTRA_TITLE = "title"
        private const val EXTRA_DEADLINE = "deadline"
        private const val EXTRA_TEST = "test"

        fun intent(context: Context, token: String, title: String, deadline: Long, test: Boolean = false): Intent =
            Intent(context, AcceptActivity::class.java)
                .putExtra(EXTRA_TOKEN, token)
                .putExtra(EXTRA_TITLE, title)
                .putExtra(EXTRA_DEADLINE, deadline)
                .putExtra(EXTRA_TEST, test)
                .addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP)
    }
}
