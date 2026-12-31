package cn.sanyu.dictionary

import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.File
import java.nio.ByteBuffer
import java.text.Normalizer

class PackedLexiconTest {
    @get:Rule val temp = TemporaryFolder()
    private val asset = File("src/main/assets/dictionary.syd")

    @Test fun checksEveryKeyAndPrefixAtNonzeroOffset() {
        val wrapped = temp.newFile()
        val padding = 137
        wrapped.outputStream().use {
            it.write(ByteArray(padding))
            asset.inputStream().use { source -> source.copyTo(it) }
            it.write(ByteArray(4096))
        }
        val index = sortedMapOf<String, MutableList<Sense>>()
        val rows = File("../data/senses.tsv").readLines().drop(1)
        for (line in rows) {
            val f = line.split('\t')
            val sense = Sense(f[0], f[1], f[2], f[3], f[4], f[5], f[6], f[7])
            val plain = Normalizer.normalize(f[3], Normalizer.Form.NFD).replace(Regex("\\p{M}"), "")
            val forms = f.subList(2, 8).filterIndexed { i, _ -> i != 3 } +
                listOf(plain) + f.getOrNull(8).orEmpty().split('|')
            for (key in forms.map(::normalize).filter(String::isNotEmpty).distinct()) {
                index.getOrPut(key) { ArrayList() }.add(sense)
            }
        }
        val prefixes = index.keys.flatMap { word -> (1 until word.length).map { word.take(it) } }.toSet()
        val channel = wrapped.inputStream().channel
        PackedLexicon(channel, padding.toLong(), asset.length()).use { pack ->
            for ((key, senses) in index) {
                assertEquals(key, Results(true, senses), pack.find(key))
            }
            for (prefix in prefixes - index.keys) {
                val matches = index.filterKeys { it.startsWith(prefix) }.values.flatten().distinct().take(5)
                assertEquals(prefix, Results(false, matches), pack.find(prefix))
            }
        }
        assertFalse(channel.isOpen)
    }

    @Test fun refusesTruncationAndCorruption() {
        val damaged = temp.newFile()
        val bytes = asset.readBytes()
        damaged.writeBytes(bytes)
        damaged.inputStream().use { input ->
            assertThrows(Exception::class.java) {
                PackedLexicon(input.channel, 0, bytes.size.toLong() - 1)
            }
        }
        // Damage the checksum of the last sense block, leaving the directory intact.
        val directory = ByteBuffer.wrap(bytes).getInt(16)
        bytes[directory - 1] = (bytes[directory - 1].toInt() xor 1).toByte()
        damaged.writeBytes(bytes)
        PackedLexicon(damaged.inputStream().channel, 0, damaged.length()).use {
            assertThrows(java.util.zip.DataFormatException::class.java) { it.find("station") }
        }
    }
}
