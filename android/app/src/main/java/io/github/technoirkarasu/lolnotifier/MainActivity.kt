package io.github.technoirkarasu.lolnotifier

import android.Manifest
import android.app.Activity
import android.app.NotificationManager
import android.content.ClipboardManager
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.graphics.Typeface
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.PowerManager
import android.provider.Settings
import android.text.Editable
import android.text.InputType
import android.text.TextWatcher
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.RadioButton
import android.widget.RadioGroup
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast

/**
 * 最初の画面。上から順に「合言葉 → 許可 → 試す」を済ませれば使える形にしてある。
 * いちばん上のカードが今の状態と、次に押すボタンを1つだけ出す。
 */
class MainActivity : Activity() {
    private lateinit var settings: AppSettings
    private lateinit var statusCard: LinearLayout
    private lateinit var statusTitle: TextView
    private lateinit var statusDetail: TextView
    private lateinit var mainButton: Button
    private lateinit var topicInput: EditText
    private lateinit var topicError: TextView
    private lateinit var overlayRow: PermissionRow
    private lateinit var lastShow: TextView
    private lateinit var showLog: ShowLog
    private var lastShowText = ""

    /** 重ねる窓を実際に置けるかの結果（null=置けた）。毎秒は試さず、許可が変わったときと数秒おきに試す。 */
    private var overlayProblem: String? = null
    private var overlayAllowedSeen: Boolean? = null
    private var ticks = 0
    private val rows = mutableListOf<PermissionRow>()
    private var lastStatus = ""

    private val handler = Handler(Looper.getMainLooper())
    private val refresh = object : Runnable {
        override fun run() {
            updateStatus()
            handler.postDelayed(this, 1000)
        }
    }

    /** 許可1つ分の行。済んでいれば ✓、まだならボタンを出す。 */
    private inner class PermissionRow(
        val title: String,
        val reason: String,
        val required: Boolean,
        val buttonLabel: String,
        val isGranted: () -> Boolean,
        val open: () -> Unit,
    ) {
        val view: LinearLayout
        private val mark = TextView(this@MainActivity)
        private val button: Button

        init {
            mark.textSize = 20f
            mark.width = dp(32)
            val texts = LinearLayout(this@MainActivity).apply {
                orientation = LinearLayout.VERTICAL
                addView(TextView(this@MainActivity).apply {
                    text = title
                    textSize = 16f
                    setTextColor(INK)
                })
                addView(TextView(this@MainActivity).apply {
                    text = reason
                    textSize = 13f
                    setTextColor(MUTED)
                })
            }
            button = smallButton(buttonLabel) { open() }
            view = LinearLayout(this@MainActivity).apply {
                orientation = LinearLayout.HORIZONTAL
                gravity = Gravity.CENTER_VERTICAL
                setPadding(0, dp(8), 0, dp(8))
                addView(mark)
                addView(texts, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
                addView(button)
            }
        }

        private var shown: Boolean? = null

        fun refresh() {
            val ok = isGranted()
            if (ok == shown) return
            shown = ok
            mark.text = if (ok) "✓" else if (required) "!" else "–"
            mark.setTextColor(if (ok) GREEN else if (required) AMBER else MUTED)
            button.visibility = if (ok) View.GONE else View.VISIBLE
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        settings = AppSettings(this)
        showLog = ShowLog(this)
        Alerts.createChannels(this)

        val column = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(20), dp(28), dp(20), dp(40))
        }

        column.addView(TextView(this).apply {
            text = getString(R.string.app_name)
            textSize = 24f
            setTypeface(typeface, Typeface.BOLD)
            setTextColor(INK)
        })
        column.addView(TextView(this).apply {
            text = "LoL でマッチが見つかると、画面いっぱいの承諾ボタンを出します。押したときだけ承諾します。"
            textSize = 14f
            setTextColor(MUTED)
            setPadding(0, dp(4), 0, dp(16))
        })

        // 今の状態と、次に押すボタン
        statusTitle = TextView(this).apply {
            textSize = 20f
            setTypeface(typeface, Typeface.BOLD)
        }
        statusDetail = TextView(this).apply {
            textSize = 14f
            setPadding(0, dp(4), 0, dp(12))
        }
        mainButton = Button(this).apply {
            isAllCaps = false
            textSize = 18f
            setTextColor(Color.WHITE)
            setOnClickListener { onMainButton() }
        }
        statusCard = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(16), dp(16), dp(16), dp(16))
            addView(statusTitle)
            addView(statusDetail)
            addView(mainButton, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(56)))
        }
        column.addView(statusCard)

        // 前回のマッチで承諾ボタンをどう出したか（うまく出ないときの手がかり）
        lastShow = TextView(this).apply {
            textSize = 13f
            setPadding(dp(4), dp(8), dp(4), 0)
            visibility = View.GONE
        }
        column.addView(lastShow)

        // ① 合言葉
        column.addView(heading("① PC と同じ合言葉を入れる"))
        column.addView(hint("PC のアプリ（LoLMatchNotifier）に出ている合言葉をそのまま入れます。" +
            "PC が自動で作った合言葉でも、PC で自分で決めた合言葉でも使えます。"))
        topicInput = EditText(this).apply {
            setText(settings.topic)
            hint = "lol-xxxx-xxxx-xxxx"
            isSingleLine = true
            textSize = 18f
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
            addTextChangedListener(object : TextWatcher {
                override fun beforeTextChanged(s: CharSequence?, start: Int, count: Int, after: Int) {}
                override fun onTextChanged(s: CharSequence?, start: Int, before: Int, count: Int) {}
                override fun afterTextChanged(s: Editable?) {
                    topicError.visibility = View.GONE
                }
            })
        }
        column.addView(LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            addView(topicInput, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
            addView(smallButton("貼り付け") { pasteTopic() })
        })
        topicError = TextView(this).apply {
            textSize = 13f
            setTextColor(RED)
            visibility = View.GONE
        }
        column.addView(topicError)

        // ② 許可
        column.addView(heading("② 許可する"))
        column.addView(hint("「!」が付いている行のボタンを押して、開いた画面で許可してください。"))
        rows += PermissionRow(
            "通知", "マッチを知らせるため（「マッチ成立」の通知を画面に出す設定のまま）", true, "許可する",
            { Readiness.notificationsReady(this) },
        ) { openNotificationSetting() }
        rows += PermissionRow("ロック中の全画面表示", "画面が消えていても承諾ボタンを出すため", true, "許可する", { Readiness.fullScreenReady(this) }) {
            openFullScreenSetting()
        }
        overlayRow = PermissionRow(
            "ほかのアプリの上に表示", "スマホを使っている最中も承諾ボタンを出すため（実際に重ねられるかも確かめます）", true, "許可する",
            { overlayProblem == null },
        ) { openOverlaySetting() }
        rows += overlayRow
        rows += PermissionRow(
            "サイレントで止められていない", "おやすみ時間などのモード中は、承諾ボタンが出ないことがあります", false, "設定を開く",
            { !Readiness.silencedNow(this) },
        ) { openChannelSetting() }
        rows += PermissionRow("電池の最適化を外す（おすすめ）", "省電力中に通知が遅れないように", false, "外す", ::batteryExempt) {
            openBatterySetting()
        }
        rows.forEach { column.addView(it.view) }

        // 使っている最中の出し方
        column.addView(heading("スマホを使っている最中にマッチしたとき"))
        column.addView(inUseChoice())
        column.addView(hint("画面が消えているときやロック中は、どちらでも画面いっぱいに出ます。"))

        column.addView(TextView(this).apply {
            text = "バージョン ${versionName()}"
            textSize = 12f
            setTextColor(MUTED)
            setPadding(0, dp(24), 0, 0)
        })

        setContentView(ScrollView(this).apply {
            setBackgroundColor(Color.WHITE)
            addView(column)
        })
    }

    override fun onResume() {
        super.onResume()
        checkOverlay(force = true)
        handler.post(refresh)
    }

    override fun onPause() {
        handler.removeCallbacks(refresh)
        super.onPause()
    }

    // --- 状態の表示 ---

    private fun missingRequired(): List<String> =
        rows.filter { it.required && it.view.visibility == View.VISIBLE && !it.isGranted() }.map { it.title }

    private fun updateStatus() {
        checkOverlay()
        updateLastShow()
        val overlayVisibility = if (settings.fullScreenWhileInUse) View.VISIBLE else View.GONE
        if (overlayRow.view.visibility != overlayVisibility) overlayRow.view.visibility = overlayVisibility
        rows.forEach { it.refresh() }
        val missing = missingRequired()
        val (title, detail, color) = when {
            !settings.running && !settings.isConfigured ->
                Triple("はじめに合言葉を入れてください", "① に PC の合言葉を入れて、このボタンを押します。", BLUE)
            !settings.running ->
                Triple("止まっています", "マッチしても通知は来ません。", GRAY)
            !Events.connected ->
                Triple("つないでいます…", "インターネットにつながると、待ち受けが始まります。", AMBER)
            missing.isNotEmpty() ->
                Triple("待ち受け中（許可が足りません）", "② で「${missing.joinToString("」「")}」を許可してください。", AMBER)
            else ->
                Triple("待ち受け中", "PC でマッチが見つかると、承諾ボタンが出ます。", GREEN)
        }
        // 毎秒呼ばれるので、変わったときだけ描き直す
        val key = "$title|$detail|$color|${settings.running}"
        if (key == lastStatus) return
        lastStatus = key
        statusTitle.text = title
        statusTitle.setTextColor(color)
        statusDetail.text = detail
        statusDetail.setTextColor(INK)
        statusCard.background = rounded(tint(color), 16)
        mainButton.text = if (settings.running) "止める" else "待ち受けを開始"
        mainButton.background = rounded(if (settings.running) GRAY else GREEN, 12)
    }

    private fun onMainButton() {
        if (settings.running) {
            settings.running = false
            ListenerService.stop(this)
            toast("待ち受けを止めました")
        } else {
            start()
        }
        updateStatus()
    }

    private fun start() {
        val topic = cleanTopic(topicInput.text.toString())
        topicInput.setText(topic)
        val error = when {
            topic.isEmpty() -> "合言葉を入れてください。"
            !AppSettings.isValidTopic(topic) -> "合言葉は英数字と - _ だけです。PC の画面の文字をそのまま入れてください。"
            else -> null
        }
        if (error != null) {
            topicError.text = error
            topicError.visibility = View.VISIBLE
            topicInput.requestFocus()
            return
        }
        settings.topic = topic
        settings.running = true
        ListenerService.stop(this)
        ListenerService.start(this)
        if (!notificationsGranted()) requestNotifications()
        toast("待ち受けを開始しました")
    }

    private fun pasteTopic() {
        val clip = getSystemService(ClipboardManager::class.java).primaryClip
        val text = clip?.takeIf { it.itemCount > 0 }?.getItemAt(0)?.coerceToText(this)?.toString().orEmpty()
        val topic = cleanTopic(text)
        if (topic.isEmpty()) return toast("コピーした文字がありません")
        topicInput.setText(topic)
        topicInput.setSelection(topic.length)
    }

    // --- 確かめる ---

    private fun checkOverlay(force: Boolean = false) {
        val allowed = Settings.canDrawOverlays(this)
        val due = force || allowed != overlayAllowedSeen || ticks % 5 == 0
        ticks++
        if (!due) return
        overlayAllowedSeen = allowed
        overlayProblem = Readiness.probeOverlay(this)
    }

    private fun updateLastShow() {
        val record = showLog.last() ?: return
        val (text, ok) = ShowLog.describe(record)
        if (text == lastShowText) return
        lastShowText = text
        lastShow.text = text
        lastShow.setTextColor(if (ok) MUTED else RED)
        lastShow.visibility = View.VISIBLE
    }

    // --- 許可 ---

    private fun notificationsGranted(): Boolean =
        getSystemService(NotificationManager::class.java).areNotificationsEnabled()

    private fun batteryExempt(): Boolean =
        getSystemService(PowerManager::class.java).isIgnoringBatteryOptimizations(packageName)

    private fun requestNotifications() {
        if (Build.VERSION.SDK_INT >= 33 &&
            checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED &&
            shouldAskInApp()
        ) {
            requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 1)
        } else {
            startActivity(Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, packageName))
        }
    }

    /** 一度「許可しない」を選ばれると、アプリからは聞けなくなるので設定画面を開く。 */
    private fun shouldAskInApp(): Boolean {
        val prefs = getSharedPreferences("ui", MODE_PRIVATE)
        val asked = prefs.getBoolean("asked_notifications", false)
        prefs.edit().putBoolean("asked_notifications", true).apply()
        return !asked || shouldShowRequestPermissionRationale(Manifest.permission.POST_NOTIFICATIONS)
    }

    /** 通知がオフなら許可を求め、「マッチ成立」だけ下げられていればその設定画面を開く。 */
    private fun openNotificationSetting() {
        if (!notificationsGranted()) requestNotifications() else openChannelSetting()
    }

    private fun openChannelSetting() {
        startActivity(
            Intent(Settings.ACTION_CHANNEL_NOTIFICATION_SETTINGS)
                .putExtra(Settings.EXTRA_APP_PACKAGE, packageName)
                .putExtra(Settings.EXTRA_CHANNEL_ID, Alerts.CH_MATCH),
        )
    }

    private fun openFullScreenSetting() {
        if (Build.VERSION.SDK_INT >= 34) {
            startActivity(Intent(Settings.ACTION_MANAGE_APP_USE_FULL_SCREEN_INTENT, Uri.parse("package:$packageName")))
        }
    }

    private fun openOverlaySetting() {
        startActivity(Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:$packageName")))
    }

    private fun openBatterySetting() {
        startActivity(Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.parse("package:$packageName")))
    }

    // --- 出し方 ---

    private fun inUseChoice(): RadioGroup {
        val group = RadioGroup(this).apply { orientation = RadioGroup.VERTICAL }
        group.addView(RadioButton(this).apply {
            id = ID_FULL
            text = "画面いっぱいの承諾ボタン（おすすめ）"
            textSize = 16f
        })
        group.addView(RadioButton(this).apply {
            id = ID_BANNER
            text = "上から出る通知だけ"
            textSize = 16f
        })
        group.check(if (settings.fullScreenWhileInUse) ID_FULL else ID_BANNER)
        group.setOnCheckedChangeListener { _, checked ->
            settings.fullScreenWhileInUse = checked == ID_FULL
            updateStatus()
        }
        return group
    }

    // --- 部品 ---

    private fun heading(text: String) = TextView(this).apply {
        this.text = text
        textSize = 17f
        setTypeface(typeface, Typeface.BOLD)
        setTextColor(INK)
        setPadding(0, dp(24), 0, dp(4))
    }

    private fun hint(text: String) = TextView(this).apply {
        this.text = text
        textSize = 13f
        setTextColor(MUTED)
        setPadding(0, 0, 0, dp(4))
    }

    private fun smallButton(text: String, onClick: () -> Unit) = Button(this).apply {
        this.text = text
        isAllCaps = false
        setOnClickListener { onClick() }
    }

    private fun versionName(): String = try {
        packageManager.getPackageInfo(packageName, 0).versionName ?: ""
    } catch (e: PackageManager.NameNotFoundException) {
        ""
    }

    private fun toast(text: String) {
        Toast.makeText(this, text, Toast.LENGTH_SHORT).show()
    }

    companion object {
        private const val ID_FULL = 1001
        private const val ID_BANNER = 1002

        private val INK = Color.rgb(30, 32, 38)
        private val MUTED = Color.rgb(110, 114, 122)
        private val GREEN = Color.rgb(22, 140, 80)
        private val AMBER = Color.rgb(196, 120, 0)
        private val BLUE = Color.rgb(30, 100, 200)
        private val GRAY = Color.rgb(120, 124, 130)
        private val RED = Color.rgb(200, 40, 40)

        /** 状態の色を薄くしてカードの背景にする。 */
        fun tint(color: Int): Int = Color.argb(28, Color.red(color), Color.green(color), Color.blue(color))

        /** 貼り付けた文字から、合言葉に使えない空白や改行を取り除く。 */
        fun cleanTopic(text: String): String = text.filterNot { it.isWhitespace() }
    }
}
