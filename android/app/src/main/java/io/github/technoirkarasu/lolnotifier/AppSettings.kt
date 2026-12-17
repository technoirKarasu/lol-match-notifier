package io.github.technoirkarasu.lolnotifier

import android.content.Context

/** 設定（PCの config.toml と同じトピック名を入れる）。 */
class AppSettings(context: Context) {
    private val prefs = context.getSharedPreferences("settings", Context.MODE_PRIVATE)

    var server: String
        get() = prefs.getString("server", DEFAULT_SERVER)!!.trim().trimEnd('/').ifEmpty { DEFAULT_SERVER }
        set(value) = prefs.edit().putString("server", value.trim().trimEnd('/')).apply()

    var topic: String
        get() = prefs.getString("topic", "")!!
        set(value) = prefs.edit().putString("topic", value.trim()).apply()

    /** 空なら「topic-reply」（PC側の既定と同じ）。 */
    var replyTopicSetting: String
        get() = prefs.getString("reply_topic", "")!!
        set(value) = prefs.edit().putString("reply_topic", value.trim()).apply()

    val replyTopic: String
        get() = replyTopicSetting.ifEmpty { "$topic-reply" }

    /** 監視を開始した状態か。再起動後に自動で監視を戻すかどうかに使う。 */
    var running: Boolean
        get() = prefs.getBoolean("running", false)
        set(value) = prefs.edit().putBoolean("running", value).apply()

    /** スマホを使っている最中の出し方。true=画面いっぱいの承諾画面、false=上から出る通知（バナー）。 */
    var fullScreenWhileInUse: Boolean
        get() = prefs.getBoolean("full_screen_in_use", true)
        set(value) = prefs.edit().putBoolean("full_screen_in_use", value).apply()

    val isConfigured: Boolean
        get() = topic.isNotEmpty()

    companion object {
        const val DEFAULT_SERVER = "https://ntfy.sh"
        private val TOPIC = Regex("^[-_A-Za-z0-9]{1,64}$")

        fun isValidTopic(topic: String): Boolean = TOPIC.matches(topic)
    }
}
