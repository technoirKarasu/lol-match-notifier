package io.github.technoirkarasu.lolnotifier

import android.content.Context
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/**
 * 前回のマッチで承諾ボタンをどう出したか（出せなかったなら理由）を残す。
 * 画面に1行で出して、うまく出ないときの原因を本人が確かめられるようにする。
 */
class ShowLog(context: Context) {
    private val prefs = context.getSharedPreferences("show_log", Context.MODE_PRIVATE)

    enum class Mode { OVERLAY, OVERLAY_FAILED, BANNER_CHOSEN, FULL_SCREEN }

    data class Record(
        val at: Long,
        val mode: Mode,
        val token: String,
        val shown: Boolean,
        val detail: String,
    )

    fun record(mode: Mode, token: String, shown: Boolean, detail: String = "", at: Long = System.currentTimeMillis()) {
        prefs.edit()
            .putLong("at", at)
            .putString("mode", mode.name)
            .putString("token", token)
            .putBoolean("shown", shown)
            .putString("detail", detail)
            .apply()
    }

    /** 全画面の承諾画面が実際に開いたとき（AcceptActivity から）に呼ぶ。 */
    fun markShown(token: String) {
        if (prefs.getString("token", null) == token) prefs.edit().putBoolean("shown", true).apply()
    }

    fun last(): Record? {
        val mode = prefs.getString("mode", null)?.let { name -> Mode.values().firstOrNull { it.name == name } } ?: return null
        return Record(
            at = prefs.getLong("at", 0),
            mode = mode,
            token = prefs.getString("token", "")!!,
            shown = prefs.getBoolean("shown", false),
            detail = prefs.getString("detail", "")!!,
        )
    }

    companion object {
        /** 1行の説明。良い結果なら ok=true。 */
        fun describe(record: Record): Pair<String, Boolean> {
            val time = SimpleDateFormat("M/d HH:mm", Locale.JAPAN).format(Date(record.at))
            val (text, ok) = when (record.mode) {
                Mode.OVERLAY -> "使っている最中だったので、画面いっぱいに出しました" to true
                Mode.OVERLAY_FAILED ->
                    "使っている最中でしたが、ほかのアプリの上に重ねられず、上から出る通知にしました" to false
                Mode.BANNER_CHOSEN -> "使っている最中だったので、設定どおり上から出る通知にしました" to true
                Mode.FULL_SCREEN ->
                    if (record.shown) "ロック中だったので、画面いっぱいに出しました" to true
                    else "ロック中だったので全画面表示を頼みましたが、Android が出しませんでした" to false
            }
            val reason = if (!ok && record.detail.isNotEmpty()) "（${record.detail}）" else ""
            return "前回のマッチ（$time）: $text$reason" to ok
        }
    }
}
