package io.github.technoirkarasu.lolnotifier

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class NtfyParserTest {
    // PC側（notifier/notify.py）が送る、マッチ成立の通知と同じ形
    private val readyCheck = """{"id":"a1","time":1700000000,"event":"message","topic":"t",""" +
        """"title":"マッチが見つかりました","message":"12秒以内に承諾してください","priority":5,""" +
        """"tags":["rotating_light"],"click":"https://ntfy.sh/t-reply/publish?message=accept%20Ab_9-x",""" +
        """"actions":[{"id":"x","action":"http","label":"承諾","url":"https://ntfy.sh/t-reply",""" +
        """"method":"POST","body":"accept Ab_9-x","clear":true}]}"""

    @Test
    fun readyCheckHasToken() {
        val e = NtfyParser.parse(readyCheck)!!
        assertEquals(Kind.READY_CHECK, e.kind)
        assertEquals("Ab_9-x", e.token)
        assertEquals(1700000000L, e.timeSec)
        assertEquals("マッチが見つかりました", e.title)
    }

    @Test
    fun tokenFromClickWhenNoButton() {
        val line = """{"event":"message","time":1,"title":"x","click":"https://ntfy.sh/r/publish?message=accept%20tok1"}"""
        assertEquals("tok1", NtfyParser.parse(line)!!.token)
    }

    @Test
    fun acceptedAndMissed() {
        val accepted = NtfyParser.parse("""{"event":"message","time":1,"title":"承諾しました","message":"PCに戻って"}""")!!
        assertEquals(Kind.ACCEPTED, accepted.kind)
        assertNull(accepted.token)
        val missed = NtfyParser.parse("""{"event":"message","time":1,"title":"マッチを逃しました","message":"x"}""")!!
        assertEquals(Kind.MISSED, missed.kind)
    }

    @Test
    fun reminderIsStillReadyCheck() {
        // 「まだ承諾していません」は token 付きの再通知なので、承諾後の通知と取り違えない
        val line = """{"event":"message","time":1,"title":"まだ承諾していません",""" +
            """"actions":[{"action":"http","body":"accept t2"}]}"""
        val e = NtfyParser.parse(line)!!
        assertEquals(Kind.READY_CHECK, e.kind)
        assertEquals("t2", e.token)
    }

    @Test
    fun ignoresKeepaliveAndGarbage() {
        assertNull(NtfyParser.parse("""{"event":"keepalive","time":1}"""))
        assertNull(NtfyParser.parse("""{"event":"open","time":1}"""))
        assertNull(NtfyParser.parse("not json"))
    }

    @Test
    fun acceptBody() {
        assertEquals("abc", NtfyParser.parseAcceptBody(" accept abc \n"))
        assertNull(NtfyParser.parseAcceptBody("accept"))
        assertNull(NtfyParser.parseAcceptBody("accept a b"))
        assertNull(NtfyParser.parseAcceptBody("decline abc"))
    }

    @Test
    fun freshness() {
        val e = NtfyParser.parse(readyCheck)!!
        assertTrue(NtfyParser.isFresh(e, 1700000005))
        assertFalse(NtfyParser.isFresh(e, 1700000030))
    }

    @Test
    fun deadlineSubtractsDeliveryTime() {
        val e = NtfyParser.parse(readyCheck)!!
        val now = 1700000002_000L
        assertEquals(now + 10_000, NtfyParser.deadlineMillis(e, now))
        // 端末の時計がずれていても、受付時間を超えたり過去になったりしない
        assertEquals(1699999995_000L + 12_000, NtfyParser.deadlineMillis(e, 1699999995_000L))
        assertEquals(1700000100_000L, NtfyParser.deadlineMillis(e, 1700000100_000L))
    }
}
