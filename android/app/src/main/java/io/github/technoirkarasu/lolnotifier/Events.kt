package io.github.technoirkarasu.lolnotifier

import android.os.Handler
import android.os.Looper
import java.util.concurrent.CopyOnWriteArrayList

/** 待ち受けサービスから画面へ、届いた通知と接続状態を伝える（アプリ内だけ）。 */
object Events {
    private val main = Handler(Looper.getMainLooper())
    private val listeners = CopyOnWriteArrayList<(MatchEvent) -> Unit>()

    @Volatile
    var connected: Boolean = false

    fun add(listener: (MatchEvent) -> Unit) {
        listeners.add(listener)
    }

    fun remove(listener: (MatchEvent) -> Unit) {
        listeners.remove(listener)
    }

    fun post(event: MatchEvent) {
        main.post { listeners.forEach { it(event) } }
    }
}
