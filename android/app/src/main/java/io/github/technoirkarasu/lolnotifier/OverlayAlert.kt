package io.github.technoirkarasu.lolnotifier

import android.content.Context
import android.graphics.PixelFormat
import android.provider.Settings
import android.view.ContextThemeWrapper
import android.view.WindowManager

/**
 * スマホを使っている最中に、ほかのアプリの上へ画面いっぱいの承諾画面を出す。
 * 「ほかのアプリの上に表示」の許可が要る。メインスレッドから呼ぶこと。
 */
object OverlayAlert {
    private var panel: AcceptPanel? = null

    val isShowing: Boolean
        get() = panel != null

    /** 出せたら true。出せなければ呼び出し側で通知に切り替える。 */
    fun show(context: Context, token: String, title: String, deadline: Long, test: Boolean = false): Boolean {
        val app = context.applicationContext
        if (!Settings.canDrawOverlays(app)) return false
        panel?.let {
            it.show(token, title, deadline, test, withSound = true)
            return true
        }
        val themed = ContextThemeWrapper(app, android.R.style.Theme_Material_NoActionBar)
        val created = AcceptPanel(themed) { hide(app) }
        val params = WindowManager.LayoutParams(
            WindowManager.LayoutParams.MATCH_PARENT,
            WindowManager.LayoutParams.MATCH_PARENT,
            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
            WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN or WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON,
            PixelFormat.OPAQUE,
        )
        return try {
            app.getSystemService(WindowManager::class.java).addView(created.view, params)
            panel = created
            created.show(token, title, deadline, test, withSound = true)
            true
        } catch (e: RuntimeException) {
            created.destroy()
            false
        }
    }

    fun hide(context: Context) {
        val current = panel ?: return
        panel = null
        current.destroy()
        try {
            context.applicationContext.getSystemService(WindowManager::class.java).removeView(current.view)
        } catch (e: RuntimeException) {
            // すでに消えている
        }
    }
}
