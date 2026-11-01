package com.example.vedaahar.voice

import java.nio.ByteBuffer
import java.nio.ByteOrder

object VoiceWav {
    const val RATE = 16000
    const val MAX_SAMPLES = 15 * RATE
    const val MAX_OUTPUT = 8 * 1024 * 1024
    fun encode(samples: ShortArray): ByteArray {
        require(samples.size in RATE..MAX_SAMPLES) { "Record between 1 and 15 seconds." }
        val bytes = samples.size * 2
        return ByteBuffer.allocate(44 + bytes).order(ByteOrder.LITTLE_ENDIAN).apply {
            put("RIFF".toByteArray(Charsets.US_ASCII)); putInt(36 + bytes); put("WAVEfmt ".toByteArray(Charsets.US_ASCII))
            putInt(16); putShort(1); putShort(1); putInt(RATE); putInt(RATE * 2); putShort(2); putShort(16)
            put("data".toByteArray(Charsets.US_ASCII)); putInt(bytes); samples.forEach { putShort(it) }
        }.array()
    }
    data class Metadata(val rate: Int, val duration: Double)
    fun metadata(bytes: ByteArray): Metadata {
        require(bytes.size in 44..MAX_OUTPUT)
        val buffer = ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN)
        fun tag(offset: Int) = String(bytes, offset, 4, Charsets.US_ASCII)
        require(tag(0) == "RIFF" && tag(8) == "WAVE" && buffer.getInt(4).toLong() + 8 == bytes.size.toLong())
        var offset = 12; var rate = 0; var count = -1; var fmt = false
        while (offset + 8 <= bytes.size) {
            val size = buffer.getInt(offset + 4)
            require(size >= 0 && offset.toLong() + 8 + size <= bytes.size)
            when (tag(offset)) {
                "fmt " -> {
                    require(!fmt && size >= 16)
                    require(buffer.getShort(offset + 8).toInt() == 1 && buffer.getShort(offset + 10).toInt() == 1)
                    rate = buffer.getInt(offset + 12)
                    require(rate in 8000..192000 && buffer.getInt(offset + 16) == rate * 2 && buffer.getShort(offset + 20).toInt() == 2 && buffer.getShort(offset + 22).toInt() == 16)
                    fmt = true
                }
                "data" -> { require(count == -1 && size % 2 == 0); count = size / 2 }
            }
            offset += 8 + size + (size % 2)
        }
        require(offset == bytes.size && fmt && count > 0 && count.toLong() <= rate.toLong() * 120)
        return Metadata(rate, count.toDouble() / rate)
    }
}
