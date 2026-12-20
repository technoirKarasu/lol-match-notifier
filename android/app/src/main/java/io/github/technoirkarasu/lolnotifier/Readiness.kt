package io.github.technoirkarasu.lolnotifier

import android.app.NotificationManager
import android.content.Context
import android.graphics.PixelFormat
import android.os.Build
import android.provider.Settings
import android.view.View
import android.view.WindowManager

/**
 * 承諾ボタンを本当に出せる状態かを、Android に聞いて確かめる。
 * 許可の有無だけでなく、通知の重要度が下げられていないか、重ねる窓を実際に置けるかまで見る。
 */
object Readiness {
    private fun nm(context: Context) = context.getSystemService(NotificationManager::class.java)

    /** アプリの通知がオンで、「マッチ成立」の通知が画面に出る重要度のままか。 */
    fun notificationsReady(context: Context): Boolean {
        val nm = nm(context)
        if (!nm.areNotificationsEnabled()) return false
        return !matchChannelLowered(context)
    }

    /** アプリの通知はオンだが、「マッチ成立」だけ重要度が下げられている（オフ・ポップアップなし）か。 */
    fun matchChannelLowered(context: Context): Boolean {
        val nm = nm(context)
        if (!nm.areNotificationsEnabled()) return false
        val channel = nm.getNotificationChannel(Alerts.CH_MATCH) ?: return false
        return channel.importance < NotificationManager.IMPORTANCE_HIGH
    }

    /** ロック中の全画面表示が許されているか（Android 14 から許可が要る）。 */
    fun fullScreenReady(context: Context): Boolean =
        Build.VERSION.SDK_INT < 34 || nm(context).canUseFullScreenIntent()

    /** サイレント（おやすみ時間など）が働いていて、「マッチ成立」がそれを越えられない状態か。 */
    fun silencedNow(context: Context): Boolean {
        val nm = nm(context)
        val filter = nm.currentInterruptionFilter
        if (filter == NotificationManager.INTERRUPTION_FILTER_ALL ||
            filter == NotificationManager.INTERRUPTION_FILTER_UNKNOWN
        ) return false
        return nm.getNotificationChannel(Alerts.CH_MATCH)?.canBypassDnd() != true
    }

    /**
     * ほかのアプリの上に、見えない小さな窓を実際に置いて、すぐ外す。
     * 置けたら null、置けなければ理由を返す。メインスレッドから呼ぶこと。
     */
    fun probeOverlay(context: Context): String? {
        val app = context.applicationContext
        if (!Settings.canDrawOverlays(app)) return "「ほかのアプリの上に表示」が許可されていません"
        val wm = app.getSystemService(WindowManager::class.java)
        val view = View(app)
        val params = WindowManager.LayoutParams(
            1, 1,
            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE,
            PixelFormat.TRANSPARENT,
        )
        return try {
            wm.addView(view, params)
            try {
                wm.removeView(view)
            } catch (e: RuntimeException) {
                // 外せなくても、置けたことは確かめられた
            }
            null
        } catch (e: RuntimeException) {
            "Android が重ねる窓を受け付けませんでした（${e.javaClass.simpleName}）"
        }
    }
}
