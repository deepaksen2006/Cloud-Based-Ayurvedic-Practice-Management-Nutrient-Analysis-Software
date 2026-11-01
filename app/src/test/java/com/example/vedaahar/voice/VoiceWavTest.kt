package com.example.vedaahar.voice

import org.junit.Test
import org.junit.Assert.*
import java.nio.ByteBuffer
import java.nio.ByteOrder

class VoiceWavTest {
    @Test fun canonicalPcm16HeaderSamplesEndianAndDuration() {
        val samples = ShortArray(16000); samples[0] = Short.MIN_VALUE; samples[1] = Short.MAX_VALUE
        val data = VoiceWav.encode(samples)
        assertEquals(32044, data.size); assertEquals("RIFF", String(data, 0, 4))
        val b = ByteBuffer.wrap(data).order(ByteOrder.LITTLE_ENDIAN)
        assertEquals(16000, b.getInt(24)); assertEquals(32000, b.getInt(28))
        assertEquals(Short.MIN_VALUE, b.getShort(44)); assertEquals(Short.MAX_VALUE, b.getShort(46))
        assertEquals(VoiceWav.Metadata(16000, 1.0), VoiceWav.metadata(data))
    }
    @Test fun inputCannotBeShorterThanOneOrLongerThanFifteenSeconds() {
        for (size in listOf(0, 15999, 240001)) try { VoiceWav.encode(ShortArray(size)); fail("Invalid length") } catch (_: IllegalArgumentException) { }
        assertEquals(15.0, VoiceWav.metadata(VoiceWav.encode(ShortArray(240000))).duration, 0.0)
    }
    @Test fun invalidStereoTruncatedAndTrailingWavAreRejected() {
        val data = VoiceWav.encode(ShortArray(16000))
        val stereo = data.copyOf().apply { this[22] = 2 }
        for (raw in listOf(byteArrayOf(), data.copyOf(data.size - 1), data + byteArrayOf(0), stereo)) {
            try { VoiceWav.metadata(raw); fail("Invalid WAV") } catch (_: IllegalArgumentException) { }
        }
    }
    @Test fun windowsFmtExtensionAndNativeTtsSampleRateAreAccepted() {
        val data = VoiceWav.encode(ShortArray(16000))
        val output = data.copyOfRange(0, 36) + byteArrayOf(0, 0) + data.copyOfRange(36, data.size)
        ByteBuffer.wrap(output).order(ByteOrder.LITTLE_ENDIAN).apply {
            putInt(4, output.size - 8); putInt(16, 18); putInt(24, 22050); putInt(28, 44100)
        }
        assertEquals(22050, VoiceWav.metadata(output).rate)
    }
}
