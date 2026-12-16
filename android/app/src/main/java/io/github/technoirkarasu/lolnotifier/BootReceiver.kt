package io.github.technoirkarasu.lolnotifier

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent

/** スマホを再起動したとき、監視中だったら待ち受けを再開する。 */
class BootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != Intent.ACTION_BOOT_COMPLETED) return
        val settings = AppSettings(context)
        if (settings.running && settings.isConfigured) ListenerService.start(context)
    }
}
