package cn.sanyu.dictionary

import org.junit.Assert.*
import org.junit.Test
import org.junit.Rule
import org.junit.rules.TemporaryFolder
import java.io.*
import java.security.*

class LexiconDeltaTest {
    @get:Rule val temp = TemporaryFolder()
    private fun digest(bytes: ByteArray) = MessageDigest.getInstance("SHA-256").digest(bytes)

    @Test fun onlySignedBoundedPatchesBasedOnThisApkAreAccepted() {
        val keys = KeyPairGenerator.getInstance("RSA").apply { initialize(2048) }.generateKeyPair()
        val slice = "abcdefghijklmnopqrstuvwxyz".toByteArray()
        val result = "abcdefghijklmnopqrstuxyz!".toByteArray()
        val base = temp.newFile().apply { writeBytes(byteArrayOf(9, 9) + slice + byteArrayOf(2)) }
        val target = temp.newFile()
        fun patch(offset: Int = 23, length: Int = -21, expected: ByteArray = result): ByteArray {
            val body = ByteArrayOutputStream()
            DataOutputStream(body).use {
                it.writeInt(0x5359442b)
                it.write(digest(slice))
                it.write(digest(expected))
                it.writeInt(result.size)
                it.writeInt(length)
                it.writeInt(0)
                it.writeInt(-3)
                it.writeInt(offset)
                it.writeInt(1)
                it.writeByte(33)
            }
            val signed = Signature.getInstance("SHA256withRSA").run {
                initSign(keys.private)
                update(body.toByteArray())
                sign()
            }
            val output = ByteArrayOutputStream()
            DataOutputStream(output).use {
                it.writeInt(signed.size)
                it.write(signed)
                it.write(body.toByteArray())
            }
            return output.toByteArray()
        }
        fun install(bytes: ByteArray, hash: ByteArray = digest(slice)) {
            base.inputStream().use {
                LexiconDelta.apply(bytes.inputStream(), keys.public, hash, it.channel, 2, slice.size.toLong(), target)
            }
        }
        val good = patch()
        install(good)
        assertArrayEquals(result, target.readBytes())
        for (bad in listOf(good.copyOf(good.size - 1), good + byteArrayOf(1),
            good.clone().also { it[5] = (it[5].toInt() xor 4).toByte() },
            patch(offset = 24), patch(length = Int.MIN_VALUE), patch(expected = slice))) {
            assertTrue(runCatching { install(bad) }.isFailure)
        }
        assertTrue(runCatching { install(good, digest(result)) }.isFailure)
    }
}
