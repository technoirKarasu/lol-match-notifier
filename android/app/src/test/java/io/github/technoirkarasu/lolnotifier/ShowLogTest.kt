package io.github.technoirkarasu.lolnotifier

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class ShowLogTest {
    private fun rec(mode: ShowLog.Mode, shown: Boolean, detail: String = "") =
        ShowLog.Record(at = 0L, mode = mode, token = "t", shown = shown, detail = detail)

    @Test
    fun overlayShownIsGood() {
        val (text, ok) = ShowLog.describe(rec(ShowLog.Mode.OVERLAY, true))
        assertTrue(ok)
        assertTrue(text.contains("画面いっぱいに出しました"))
    }

    @Test
    fun overlayFailureCarriesReason() {
        val (text, ok) = ShowLog.describe(rec(ShowLog.Mode.OVERLAY_FAILED, false, "理由X"))
        assertFalse(ok)
        assertTrue(text.contains("重ねられず"))
        assertTrue(text.endsWith("（理由X）"))
    }

    @Test
    fun fullScreenNotOpenedIsBad() {
        val (text, ok) = ShowLog.describe(rec(ShowLog.Mode.FULL_SCREEN, false))
        assertFalse(ok)
        assertTrue(text.contains("Android が出しませんでした"))
        assertTrue(text.endsWith("出しませんでした"))
    }

    @Test
    fun fullScreenOpenedIsGood() {
        assertTrue(ShowLog.describe(rec(ShowLog.Mode.FULL_SCREEN, true)).second)
    }

    @Test
    fun bannerChosenIsGood() {
        val (text, ok) = ShowLog.describe(rec(ShowLog.Mode.BANNER_CHOSEN, true))
        assertTrue(ok)
        assertEquals(true, text.startsWith("前回のマッチ（"))
    }
}
