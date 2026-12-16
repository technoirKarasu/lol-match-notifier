package io.github.technoirkarasu.lolnotifier

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.graphics.drawable.Icon
import android.media.AudioAttributes
import android.media.RingtoneManager

/** 通知の表示。 */
object Alerts {
    private const val CH_SERVICE = "service"
    private const val CH_MATCH = "match_v1"
    private const val CH_INFO = "info"

    const val ID_SERVICE = 1
    private const val ID_MATCH = 2
    private const val ID_INFO = 3

    fun createChannels(context: Context) {
        val nm = context.getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(
            NotificationChannel(CH_SERVICE, "待ち受け中の表示", NotificationManager.IMPORTANCE_MIN)
        )
        val sound = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_ALARM)
            ?: RingtoneManager.getDefaultUri(RingtoneManager.TYPE_NOTIFICATION)
        val match = NotificationChannel(CH_MATCH, "マッチ成立", NotificationManager.IMPORTANCE_HIGH).apply {
            description = "マッチが見つかったときの全画面の承諾画面"
            enableVibration(true)
            vibrationPattern = longArrayOf(0, 600, 250, 600, 250, 600)
            setSound(
                sound,
                AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_ALARM)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                    .build(),
            )
            lockscreenVisibility = Notification.VISIBILITY_PUBLIC
        }
        nm.createNotificationChannel(match)
        nm.createNotificationChannel(
            NotificationChannel(CH_INFO, "承諾の結果", NotificationManager.IMPORTANCE_DEFAULT)
        )
    }

    fun serviceNotification(context: Context, text: String): Notification {
        val open = PendingIntent.getActivity(
            context, 10, Intent(context, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE,
        )
        return Notification.Builder(context, CH_SERVICE)
            .setSmallIcon(R.drawable.ic_stat)
            .setContentTitle("マッチ成立を待っています")
            .setContentText(text)
            .setContentIntent(open)
            .setOngoing(true)
            .build()
    }

    /** マッチ成立。ロック中は全画面の承諾画面になり、使用中は上から出る通知に「承諾」ボタンが付く。 */
    fun showMatch(context: Context, event: MatchEvent, deadline: Long) {
        val token = event.token ?: return
        val screen = PendingIntent.getActivity(
            context, 20, AcceptActivity.intent(context, token, event.title, deadline),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        val accept = PendingIntent.getBroadcast(
            context, 21, AcceptReceiver.intent(context, token),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        val timeout = (deadline - System.currentTimeMillis() + 3000).coerceAtLeast(1000)
        val notification = Notification.Builder(context, CH_MATCH)
            .setSmallIcon(R.drawable.ic_stat)
            .setContentTitle(event.title)
            .setContentText(event.message)
            .setCategory(Notification.CATEGORY_CALL)
            .setVisibility(Notification.VISIBILITY_PUBLIC)
            .setFullScreenIntent(screen, true)
            .setContentIntent(screen)
            .addAction(
                Notification.Action.Builder(Icon.createWithResource(context, R.drawable.ic_stat), "承諾", accept).build()
            )
            .setAutoCancel(true)
            .setTimeoutAfter(timeout)
            .build()
        context.getSystemService(NotificationManager::class.java).notify(ID_MATCH, notification)
    }

    fun cancelMatch(context: Context) {
        context.getSystemService(NotificationManager::class.java).cancel(ID_MATCH)
    }

    fun showInfo(context: Context, title: String, message: String) {
        val notification = Notification.Builder(context, CH_INFO)
            .setSmallIcon(R.drawable.ic_stat)
            .setContentTitle(title)
            .setContentText(message)
            .setAutoCancel(true)
            .setTimeoutAfter(60_000)
            .build()
        context.getSystemService(NotificationManager::class.java).notify(ID_INFO, notification)
    }
}
