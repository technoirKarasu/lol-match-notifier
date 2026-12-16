package io.github.technoirkarasu.lolnotifier

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent

/** 通知の「承諾」ボタン。画面を開かずにそのまま送る。 */
class AcceptReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val token = intent.getStringExtra(EXTRA_TOKEN) ?: return
        val settings = AppSettings(context)
        val pending = goAsync()
        Alerts.cancelMatch(context)
        Http.postAccept(settings.server, settings.replyTopic, token) { ok, _, error ->
            if (!ok) Alerts.showInfo(context, "承諾を送れませんでした", error ?: "")
            pending.finish()
        }
    }

    companion object {
        private const val EXTRA_TOKEN = "token"

        fun intent(context: Context, token: String): Intent =
            Intent(context, AcceptReceiver::class.java).putExtra(EXTRA_TOKEN, token)
    }
}
