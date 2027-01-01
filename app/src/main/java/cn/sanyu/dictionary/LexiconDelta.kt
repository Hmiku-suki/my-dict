package cn.sanyu.dictionary

import java.io.*
import java.nio.ByteBuffer
import java.nio.channels.FileChannel
import java.security.MessageDigest
import java.security.PublicKey
import java.security.Signature

/** A patch is always relative to the bundled pack. A failed update cannot damage it. */
internal object LexiconDelta {
    private const val LIMIT = 160 * 1024 * 1024

    fun apply(source: InputStream, signer: PublicKey, baseHash: ByteArray,
              base: FileChannel, start: Long, length: Long, output: File) {
        val data = DataInputStream(BufferedInputStream(source))
        val signature = ByteArray(data.readInt().also { require(it in 128..1024) })
        data.readFully(signature)
        val verifier = Signature.getInstance("SHA256withRSA").apply { initVerify(signer) }
        val reader = DataInputStream(object : FilterInputStream(data) {
            override fun read(): Int = super.read().also { if (it >= 0) verifier.update(it.toByte()) }
            override fun read(b: ByteArray, off: Int, len: Int): Int =
                super.read(b, off, len).also { if (it > 0) verifier.update(b, off, it) }
        })
        require(reader.readInt() == 0x5359442b)
        fun hash() = ByteArray(32).also { reader.readFully(it) }
        require(hash().contentEquals(baseHash)) { "Patch requires another APK" }
        val targetHash = hash()
        var remaining = reader.readInt().also { require(it in 24..LIMIT) }
        val digest = MessageDigest.getInstance("SHA-256")
        val buffer = ByteArray(64 * 1024)
        FileOutputStream(output).use { dest ->
            var ops = 0
            while (remaining > 0) {
                val n = reader.readInt()
                require(++ops <= 100000 && n != 0 && n in -remaining..remaining)
                var left = kotlin.math.abs(n)
                remaining -= left
                var offset = if (n < 0) reader.readInt().toLong() else 0L
                if (n < 0) require(offset >= 0 && offset + left <= length)
                while (left > 0) {
                    val amount = minOf(left, buffer.size)
                    if (n < 0) {
                        val dst = ByteBuffer.wrap(buffer, 0, amount)
                        while (dst.hasRemaining()) {
                            check(base.read(dst, start + offset + dst.position()) > 0)
                        }
                        offset += amount
                    } else reader.readFully(buffer, 0, amount)
                    digest.update(buffer, 0, amount)
                    dest.write(buffer, 0, amount)
                    left -= amount
                }
            }
            require(reader.read() == -1 && verifier.verify(signature))
            require(digest.digest().contentEquals(targetHash))
            dest.fd.sync()
        }
    }
}
