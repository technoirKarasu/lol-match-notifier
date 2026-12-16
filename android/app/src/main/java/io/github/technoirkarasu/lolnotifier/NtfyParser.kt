package io.github.technoirkarasu.lolnotifier

import org.json.JSONObject
import java.net.URLDecoder

/** PCから届いた通知の種類。 */
enum class Kind { READY_CHECK, ACCEPTED, MISSED, OTHER }

/** ntfy の 1 メッセージを、このアプリで使う形にしたもの。 */
data class MatchEvent(
    val id: String,
    val timeSec: Long,
    val title: String,
    val message: String,
    val kind: Kind,
    val token: String?,
)

/**
 * ntfy の JSON ストリーム（GET /<topic>/json）の 1 行を読む。
 *
 * マッチ成立の通知には、PC側が承諾ボタン（actions の body）と通知タップ（click）の両方に
 * 「accept <token>」を入れて送っている。その token があればマッチ成立とみなす。
 * 承諾後とマッチを逃したときの通知は、PC側（notifier/watcher.py）のタイトルで見分ける。
 */
object NtfyParser {
    /** LoL の承諾の受付時間（12秒）。 */
    const val READY_CHECK_MILLIS = 12_000L

    /** これより古いマッチ成立の通知は、つなぎ直したときの古いものとして鳴らさない。 */
    const val MAX_AGE_SEC = 20L

    const val TITLE_ACCEPTED = "承諾しました"
    const val TITLE_MISSED = "マッチを逃しました"

    fun parse(line: String): MatchEvent? {
        val json = try {
            JSONObject(line)
        } catch (e: Exception) {
            return null
        }
        if (json.optString("event") != "message") return null
        val title = json.optString("title")
        val message = json.optString("message")
        val token = tokenFrom(json)
        val kind = when {
            token != null -> Kind.READY_CHECK
            title.contains(TITLE_ACCEPTED) -> Kind.ACCEPTED
            title.contains(TITLE_MISSED) -> Kind.MISSED
            else -> Kind.OTHER
        }
        return MatchEvent(json.optString("id"), json.optLong("time"), title, message, kind, token)
    }

    /** 「accept <token>」なら token を返す。PC側の parse_accept と同じ読み方。 */
    fun parseAcceptBody(body: String): String? {
        val parts = body.trim().split(Regex("\\s+"))
        return if (parts.size == 2 && parts[0] == "accept" && parts[1].isNotEmpty()) parts[1] else null
    }

    fun isFresh(event: MatchEvent, nowSec: Long): Boolean = nowSec - event.timeSec <= MAX_AGE_SEC

    /** 受付の締め切り（端末の時計で）。通知が届くまでにかかった時間を差し引く。 */
    fun deadlineMillis(event: MatchEvent, nowMillis: Long): Long {
        val elapsed = (nowMillis - event.timeSec * 1000).coerceIn(0L, READY_CHECK_MILLIS)
        return nowMillis + READY_CHECK_MILLIS - elapsed
    }

    private fun tokenFrom(json: JSONObject): String? {
        val actions = json.optJSONArray("actions")
        if (actions != null) {
            for (i in 0 until actions.length()) {
                val action = actions.optJSONObject(i) ?: continue
                parseAcceptBody(action.optString("body"))?.let { return it }
            }
        }
        val query = json.optString("click").substringAfter('?', "")
        for (pair in query.split('&')) {
            val eq = pair.indexOf('=')
            if (eq < 0) continue
            val key = pair.substring(0, eq)
            if (key == "message" || key == "m") {
                parseAcceptBody(URLDecoder.decode(pair.substring(eq + 1), "UTF-8"))?.let { return it }
            }
        }
        return null
    }
}
