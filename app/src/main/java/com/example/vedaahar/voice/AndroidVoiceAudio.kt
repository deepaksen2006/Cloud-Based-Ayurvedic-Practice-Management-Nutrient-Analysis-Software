package com.example.vedaahar.voice

import android.annotation.SuppressLint
import android.media.*
import android.os.SystemClock
import kotlinx.coroutines.*
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicReference
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException

class AndroidVoiceRecorder : VoiceRecorder {
    private class Capture {
        val stopped = AtomicBoolean(false)
        val discarded = AtomicBoolean(false)
        @Volatile var audio: AudioRecord? = null
    }
    private val capture = AtomicReference<Capture?>()
    internal val isCapturing: Boolean
        get() = runCatching { capture.get()?.audio?.recordingState == AudioRecord.RECORDSTATE_RECORDING }.getOrDefault(false)
    override fun stop() { capture.get()?.stopped?.set(true) }
    override fun cancel() {
        capture.get()?.let { value ->
            value.discarded.set(true); value.stopped.set(true)
            runCatching { value.audio?.stop() }
        }
    }
    @SuppressLint("MissingPermission") // UI requests permission; revocation is caught below/by VM.
    override suspend fun record(): ByteArray {
        val current = Capture()
        if (!capture.compareAndSet(null, current)) throw VoiceFailure("The microphone is stopping. Please try again.")
        return try { withContext(Dispatchers.IO) {
        val samples = ShortArray(VoiceWav.MAX_SAMPLES)
        var count = 0
        try {
            if (current.stopped.get()) throw VoiceFailure("Record at least one second before stopping. Please retry.")
            val minimum = AudioRecord.getMinBufferSize(16000, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
            if (minimum <= 0) throw VoiceFailure("This device cannot record 16 kHz audio. Use Type Instead.")
            val audio = AudioRecord.Builder().setAudioSource(MediaRecorder.AudioSource.MIC)
                .setAudioFormat(AudioFormat.Builder().setSampleRate(16000).setChannelMask(AudioFormat.CHANNEL_IN_MONO).setEncoding(AudioFormat.ENCODING_PCM_16BIT).build())
                .setBufferSizeInBytes(maxOf(minimum, 6400)).build()
            current.audio = audio
            if (audio.state != AudioRecord.STATE_INITIALIZED || audio.sampleRate != 16000 || audio.channelCount != 1 || audio.audioFormat != AudioFormat.ENCODING_PCM_16BIT)
                throw VoiceFailure("The microphone format is unavailable. Use Type Instead.")
            if (current.discarded.get()) throw CancellationException()
            audio.startRecording()
            if (audio.recordingState != AudioRecord.RECORDSTATE_RECORDING) throw VoiceFailure("The microphone could not start. Use Type Instead.")
            val started = SystemClock.elapsedRealtime()
            while (isActive && !current.stopped.get() && count < samples.size && SystemClock.elapsedRealtime() - started < 15000) {
                val read = audio.read(samples, count, minOf(1600, samples.size - count), AudioRecord.READ_NON_BLOCKING)
                if (read < 0) {
                    if (current.discarded.get()) throw CancellationException()
                    throw VoiceFailure("The microphone stopped unexpectedly. Retry or use Type Instead.")
                }
                count += read
                delay(10)
            }
            ensureActive()
            if (current.discarded.get()) throw CancellationException()
            if (count < 16000) throw VoiceFailure("Record at least one second before stopping. Please retry.")
            val exact = samples.copyOf(count)
            try { VoiceWav.encode(exact) } finally { exact.fill(0) }
        } finally {
            runCatching { current.audio?.stop() }
            runCatching { current.audio?.release() }; current.audio = null
            samples.fill(0)
        }
        } } finally { capture.compareAndSet(current, null) }
    }
}

class AndroidVoicePlayer : VoicePlayer {
    private var player: MediaPlayer? = null
    override fun stop() { player?.let { runCatching { it.stop() }; it.release() }; player = null }
    override suspend fun play(wav: ByteArray) = withContext(Dispatchers.Main.immediate) {
        stop()
        val source = MemoryAudio(wav)
        val audio = MediaPlayer()
        player = audio
        try {
            suspendCancellableCoroutine<Unit> { continuation ->
                continuation.invokeOnCancellation { stop() }
                audio.setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ASSISTANCE_ACCESSIBILITY)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
                audio.setDataSource(source)
                audio.setOnPreparedListener { if (continuation.isActive) it.start() }
                audio.setOnCompletionListener { if (continuation.isActive) continuation.resume(Unit) }
                audio.setOnErrorListener { _, _, _ ->
                    if (continuation.isActive) continuation.resumeWithException(VoiceFailure("Question audio could not play. Read the options or retry."))
                    true
                }
                audio.prepareAsync()
            }
        } finally {
            if (player === audio) { audio.release(); player = null }
            source.close()
        }
    }
    private class MemoryAudio(private val bytes: ByteArray) : MediaDataSource() {
        override fun getSize() = bytes.size.toLong()
        override fun readAt(position: Long, buffer: ByteArray, offset: Int, size: Int): Int {
            if (position < 0 || position >= bytes.size) return -1
            val count = minOf(size, bytes.size - position.toInt())
            bytes.copyInto(buffer, offset, position.toInt(), position.toInt() + count)
            return count
        }
        override fun close() { bytes.fill(0) }
    }
}
