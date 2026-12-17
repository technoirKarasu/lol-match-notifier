package io.github.technoirkarasu.lolnotifier

import android.Manifest
import android.app.Activity
import android.app.NotificationManager
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.PowerManager
import android.provider.Settings
import android.text.InputType
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.RadioButton
import android.widget.RadioGroup
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast

/** 設定と許可の画面。PCの config.toml と同じトピック名を入れて「開始」を押す。 */
class MainActivity : Activity() {
    private lateinit var settings: AppSettings
    private lateinit var serverInput: EditText
    private lateinit var topicInput: EditText
    private lateinit var replyInput: EditText
    private lateinit var statusView: TextView

    private val handler = Handler(Looper.getMainLooper())
    private val refresh = object : Runnable {
        override fun run() {
            updateStatus()
            handler.postDelayed(this, 1000)
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        settings = AppSettings(this)
        Alerts.createChannels(this)

        val column = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(20), dp(24), dp(20), dp(32))
        }
        fun label(text: String) = TextView(this).apply {
            this.text = text
            textSize = 14f
            setPadding(0, dp(12), 0, dp(2))
        }
        fun input(value: String, hint: String) = EditText(this).apply {
            setText(value)
            this.hint = hint
            isSingleLine = true
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI
        }
        fun button(text: String, onClick: () -> Unit) = Button(this).apply {
            this.text = text
            isAllCaps = false
            setOnClickListener { onClick() }
        }

        statusView = TextView(this).apply {
            textSize = 15f
            setPadding(0, 0, 0, dp(8))
        }
        serverInput = input(settings.server, AppSettings.DEFAULT_SERVER)
        topicInput = input(settings.topic, "PCの ntfy_topic と同じ名前")
        replyInput = input(settings.replyTopicSetting, "空ならトピック名-reply")

        column.addView(statusView)
        column.addView(label("ntfy のトピック名（PCの config.toml の ntfy_topic）"))
        column.addView(topicInput)
        column.addView(label("返信用トピック名（PCで ntfy_reply_topic を書いた場合だけ）"))
        column.addView(replyInput)
        column.addView(label("ntfy サーバー"))
        column.addView(serverInput)
        column.addView(button("保存して待ち受けを開始") { saveAndStart() })
        column.addView(button("待ち受けを止める") { stop() })
        column.addView(label("スマホを使っている最中にマッチしたときの出し方"))
        column.addView(inUseChoice())
        column.addView(label("気づきやすくするための許可（上から順に）"))
        column.addView(button("1. 通知を許可") { requestNotifications() })
        column.addView(button("2. ロック中の全画面表示を許可") { openFullScreenSetting() })
        column.addView(button("3. 使用中も承諾画面を前に出す（ほかのアプリの上に表示）") { openOverlaySetting() })
        column.addView(button("4. 電池の最適化を外す（届く遅れを防ぐ）") { openBatterySetting() })
        column.addView(label("確認"))
        column.addView(button("承諾画面をテスト表示（PCには送らない）") { showTest() })
        column.addView(
            label("ロック中は、2. を許可していれば常に画面いっぱいに出ます。" +
                "使用中に画面いっぱいで出すには 3. の許可も必要です。許可がないと上から出る通知になります。"),
        )

        setContentView(ScrollView(this).apply { addView(column) })
    }

    override fun onResume() {
        super.onResume()
        handler.post(refresh)
    }

    override fun onPause() {
        handler.removeCallbacks(refresh)
        super.onPause()
    }

    private fun saveAndStart() {
        val topic = topicInput.text.toString().trim()
        val reply = replyInput.text.toString().trim()
        val server = serverInput.text.toString().trim().ifEmpty { AppSettings.DEFAULT_SERVER }
        when {
            !AppSettings.isValidTopic(topic) -> return toast("トピック名は英数字・_・- で64文字までです")
            reply.isNotEmpty() && !AppSettings.isValidTopic(reply) -> return toast("返信用トピック名は英数字・_・- で64文字までです")
            !(server.startsWith("https://") || server.startsWith("http://")) -> return toast("サーバーは https:// から書いてください")
        }
        settings.topic = topic
        settings.replyTopicSetting = reply
        settings.server = server
        settings.running = true
        requestNotifications()
        ListenerService.stop(this)
        ListenerService.start(this)
        toast("待ち受けを開始しました")
    }

    private fun stop() {
        settings.running = false
        ListenerService.stop(this)
        toast("待ち受けを止めました")
    }

    private fun requestNotifications() {
        if (Build.VERSION.SDK_INT >= 33 &&
            checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) {
            requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 1)
        } else {
            openAppNotificationSettings()
        }
    }

    private fun openAppNotificationSettings() {
        startActivity(Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, packageName))
    }

    private fun openFullScreenSetting() {
        if (Build.VERSION.SDK_INT >= 34) {
            startActivity(Intent(Settings.ACTION_MANAGE_APP_USE_FULL_SCREEN_INTENT, Uri.parse("package:$packageName")))
        } else {
            toast("この Android では設定は不要です")
        }
    }

    /** 使用中の出し方を選ぶ（画面いっぱい／バナー）。押した時点で保存する。 */
    private fun inUseChoice(): RadioGroup {
        val group = RadioGroup(this).apply { orientation = RadioGroup.VERTICAL }
        val full = RadioButton(this).apply {
            id = ID_FULL
            text = "画面いっぱいのデカボタン"
            textSize = 16f
        }
        val banner = RadioButton(this).apply {
            id = ID_BANNER
            text = "上から出る通知（バナー）だけ"
            textSize = 16f
        }
        group.addView(full)
        group.addView(banner)
        group.check(if (settings.fullScreenWhileInUse) ID_FULL else ID_BANNER)
        group.setOnCheckedChangeListener { _, checked ->
            val wantFull = checked == ID_FULL
            settings.fullScreenWhileInUse = wantFull
            if (wantFull && !Settings.canDrawOverlays(this)) {
                toast("画面いっぱいで出すには「ほかのアプリの上に表示」を許可してください")
                openOverlaySetting()
            }
            updateStatus()
        }
        return group
    }

    private fun openOverlaySetting() {
        startActivity(Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:$packageName")))
    }

    private fun openBatterySetting() {
        val power = getSystemService(PowerManager::class.java)
        if (power.isIgnoringBatteryOptimizations(packageName)) {
            toast("もう外れています")
            return
        }
        startActivity(Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.parse("package:$packageName")))
    }

    private fun showTest() {
        val deadline = System.currentTimeMillis() + NtfyParser.READY_CHECK_MILLIS
        if (OverlayAlert.show(this, "test", "マッチが見つかりました（テスト）", deadline, test = true)) return
        startActivity(
            AcceptActivity.intent(
                this, "test", "マッチが見つかりました（テスト）",
                System.currentTimeMillis() + NtfyParser.READY_CHECK_MILLIS, test = true,
            ),
        )
    }

    private fun updateStatus() {
        val nm = getSystemService(NotificationManager::class.java)
        val notifications = nm.areNotificationsEnabled()
        val fullScreen = Build.VERSION.SDK_INT < 34 || nm.canUseFullScreenIntent()
        val overlay = Settings.canDrawOverlays(this)
        val battery = getSystemService(PowerManager::class.java).isIgnoringBatteryOptimizations(packageName)
        val connection = when {
            !settings.running -> "止まっています"
            Events.connected -> "接続中（マッチ成立を待っています）"
            else -> "接続しています…"
        }
        fun mark(ok: Boolean) = if (ok) "✓" else "✗"
        statusView.text = buildString {
            append("待ち受け: ").append(connection).append('\n')
            append(mark(notifications)).append(" 通知  ")
            append(mark(fullScreen)).append(" 全画面  ")
            append(mark(overlay)).append(" 前に出す  ")
            append(mark(battery)).append(" 電池")
            if (settings.fullScreenWhileInUse && !overlay) {
                append('\n').append("※ 使用中を画面いっぱいにするには 3. の許可が必要です")
            }
        }
        statusView.setTextColor(if (settings.running && Events.connected) Color.rgb(30, 130, 70) else Color.DKGRAY)
    }

    companion object {
        private const val ID_FULL = 1001
        private const val ID_BANNER = 1002
    }

    private fun toast(text: String) {
        Toast.makeText(this, text, Toast.LENGTH_SHORT).show()
    }
}
