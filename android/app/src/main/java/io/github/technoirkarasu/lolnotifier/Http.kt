package io.github.technoirkarasu.lolnotifier

import android.os.SystemClock
import okhttp3.Call
import okhttp3.Callback
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import java.io.IOException
import java.util.concurrent.TimeUnit

/**
 * ntfy との通信。
 *
 * 待ち受けと承諾の送信で同じ接続プールを使う。HTTP/2 なら待ち受け中の接続にそのまま乗せて送れ、
 * そうでなくてもマッチ成立の時点で接続を温めておくので、承諾を押したときに接続からやり直さずに済む。
 */
object Http {
    val client: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(5, TimeUnit.SECONDS)
        .readTimeout(10, TimeUnit.SECONDS)
        .writeTimeout(10, TimeUnit.SECONDS)
        .pingInterval(30, TimeUnit.SECONDS)
        .build()

    /** 待ち受け用。ntfy は 45 秒ごとに keepalive を送るので、読み取りの待ち時間を長めにする。 */
    val streamClient: OkHttpClient = client.newBuilder()
        .readTimeout(120, TimeUnit.SECONDS)
        .build()

    /** 承諾を押す前に、送信先への接続を用意しておく。 */
    fun prewarm(server: String) {
        val request = Request.Builder().url("$server/v1/health").build()
        client.newCall(request).enqueue(object : Callback {
            override fun onFailure(call: Call, e: IOException) {}
            override fun onResponse(call: Call, response: Response) {
                response.close()
            }
        })
    }

    /** 返信用トピックに「accept <token>」を送る。結果はバックグラウンドのスレッドで返る。 */
    fun postAccept(
        server: String,
        replyTopic: String,
        token: String,
        done: (ok: Boolean, millis: Long, error: String?) -> Unit,
    ) {
        val started = SystemClock.elapsedRealtime()
        val request = Request.Builder()
            .url("$server/$replyTopic")
            .post("accept $token".toRequestBody("text/plain; charset=utf-8".toMediaType()))
            .build()
        client.newCall(request).enqueue(object : Callback {
            override fun onFailure(call: Call, e: IOException) {
                done(false, SystemClock.elapsedRealtime() - started, e.message ?: e.javaClass.simpleName)
            }

            override fun onResponse(call: Call, response: Response) {
                response.use {
                    val ok = it.isSuccessful
                    done(ok, SystemClock.elapsedRealtime() - started, if (ok) null else "HTTP ${it.code}")
                }
            }
        })
    }
}
