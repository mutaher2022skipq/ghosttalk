package com.ghosttalk.app.communication

import com.ghosttalk.app.audio.VoiceCodec
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/**
 * Push-to-talk voice messages — same format as Python communication/voice_message.py.
 *
 * Plaintext payload of each VOICE_DATA fragment (encrypted when a cipher is active):
 *   [0] codec id (0x01 = GT-LPC8)  [1] message id  [2] fragment index  [3] fragment count
 *   [4] frames in this fragment (1..25)  [5..] packed 44-bit codec frames
 * Flags: COMPRESSED | IS_FRAGMENT (| LAST_FRAGMENT) | ENCRYPTED.
 */
object VoiceMessage {
    const val CODEC_ID = 0x01
    const val FRAMES_PER_FRAGMENT = 25           // 1.0 s of speech
    const val MAX_MESSAGE_SECONDS = 5.0
    const val REASSEMBLY_TIMEOUT_MS = 8_000L

    fun splitIntoPayloads(frames: List<Long>, messageId: Int): List<ByteArray> {
        val chunks = frames.chunked(FRAMES_PER_FRAGMENT)
        return chunks.mapIndexed { idx, chunk ->
            byteArrayOf(
                CODEC_ID.toByte(), (messageId and 0xFF).toByte(), idx.toByte(),
                chunks.size.toByte(), chunk.size.toByte()
            ) + VoiceCodec.packFrames(chunk)
        }
    }

    data class Fragment(val messageId: Int, val index: Int, val count: Int, val frames: List<Long>)

    fun parsePayload(payload: ByteArray): Fragment {
        require(payload.size >= 5 && (payload[0].toInt() and 0xFF) == CODEC_ID) { "not a GT-LPC8 voice fragment" }
        val msgId = payload[1].toInt() and 0xFF
        val idx = payload[2].toInt() and 0xFF
        val count = payload[3].toInt() and 0xFF
        val n = payload[4].toInt() and 0xFF
        require(count > 0 && idx < count && n in 1..FRAMES_PER_FRAGMENT) { "bad fragment header" }
        return Fragment(msgId, idx, count, VoiceCodec.unpackFrames(payload, 5, n))
    }

    fun trimSilence(frames: List<Long>): List<Long> {
        var start = 0
        var end = frames.size
        while (start < end && VoiceCodec.isSilent(frames[start])) start++
        while (end > start && VoiceCodec.isSilent(frames[end - 1])) end--
        return frames.subList(start, end)
    }
}

/**
 * Collects fragments per (sender, message id). Calls onProgress(received, total) for each
 * new fragment and onComplete(frames, received, total) once — when all arrived or after a
 * timeout. Missing fragments become null frames (silence). Call from one thread only.
 */
class VoiceReassembler(
    private val scope: CoroutineScope,
    private val onProgress: (received: Int, total: Int) -> Unit,
    private val onComplete: (frames: List<Long?>, received: Int, total: Int) -> Unit
) {
    private class Pending(val count: Int) {
        val fragments = HashMap<Int, List<Long>>()
        var timeoutJob: Job? = null
    }

    private val pending = HashMap<Long, Pending>()
    private val done = HashMap<Long, Long>()   // key -> finish time (ms)

    private fun key(senderId: Int, msgId: Int): Long = (senderId.toLong() shl 8) or msgId.toLong()

    @Synchronized
    fun add(senderId: Int, payload: ByteArray) {
        val frag = VoiceMessage.parsePayload(payload)
        val k = key(senderId, frag.messageId)
        val now = System.currentTimeMillis()
        done.entries.removeAll { now - it.value > 60_000L }
        if (k in done) return

        var p = pending[k]
        if (p == null || p.count != frag.count) {
            p?.timeoutJob?.cancel()
            p = Pending(frag.count)
            pending[k] = p
        }
        if (frag.index in p.fragments) return
        p.fragments[frag.index] = frag.frames
        p.timeoutJob?.cancel()

        onProgress(p.fragments.size, p.count)
        if (p.fragments.size == p.count) {
            finish(k)
        } else {
            p.timeoutJob = scope.launch {
                delay(VoiceMessage.REASSEMBLY_TIMEOUT_MS)
                finish(k)
            }
        }
    }

    @Synchronized
    private fun finish(k: Long) {
        val p = pending.remove(k) ?: return
        p.timeoutJob?.cancel()
        done[k] = System.currentTimeMillis()
        val frames = ArrayList<Long?>()
        for (i in 0 until p.count) {
            val part = p.fragments[i]
            if (part != null) frames.addAll(part)
            else repeat(VoiceMessage.FRAMES_PER_FRAGMENT) { frames.add(null) }
        }
        while (frames.isNotEmpty() && frames.last() == null) frames.removeAt(frames.size - 1)
        onComplete(frames, p.fragments.size, p.count)
    }

    @Synchronized
    fun cancelAll() {
        for (p in pending.values) p.timeoutJob?.cancel()
        pending.clear()
    }
}
