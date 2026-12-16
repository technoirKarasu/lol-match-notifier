package io.github.technoirkarasu.lolnotifier

import android.content.Context
import android.graphics.drawable.GradientDrawable

/** 画面をコードで組むための小さな道具。 */
fun Context.dp(value: Int): Int = (value * resources.displayMetrics.density).toInt()

fun Context.rounded(color: Int, radiusDp: Int): GradientDrawable = GradientDrawable().apply {
    setColor(color)
    cornerRadius = dp(radiusDp).toFloat()
}
