package cn.sanyu.dictionary

import java.io.Closeable
import java.nio.ByteBuffer
import java.nio.channels.FileChannel
import java.util.zip.Inflater

/**
 * Immutable SYD1 dictionary. Only the block directory is loaded on open.
 * The channel can refer to a slice of a larger file (e.g. an uncompressed APK asset).
 * Access is confined to the search worker. See tools/pack.py for the matching writer.
 */
internal class PackedLexicon(
    private val channel: FileChannel,
    private val base: Long,
    private val length: Long,
    private val cacheBytes: Int = 1024 * 1024,
    private val prefixWindow: Int = 5
) : Closeable {
    private val sensesPerBlock: Int
    private val senseCount: Int
    private val offsets: IntArray
    private val anchors: Array<ByteArray>
    private val seed: ByteArray
    private val cache = LinkedHashMap<Int, ByteArray>(64, 0.75f, true)
    private var cacheSize = 0

    init {
        require(base >= 0 && length in 24L..Int.MAX_VALUE.toLong())
        val header = ByteBuffer.wrap(read(0, 24))
        require(header.int == 0x53594431) { "Unsupported dictionary version" }
        val groups = header.int
        senseCount = header.int
        sensesPerBlock = header.int
        val directory = header.int
        val rawBytes = header.int
        require(groups > 0 && senseCount > 0 && sensesPerBlock > 0)
        require(directory in 25 until length && length - directory <= 34L * 1024 * 1024)
        require(rawBytes in 1..(32 shl 20))
        val blocks = groups.toLong() + (senseCount - 1) / sensesPerBlock + 1
        require((blocks + 1) * 4 + groups * 2L <= rawBytes)
        val catalog = Reader(inflate(read(directory, length.toInt() - directory), 0, rawBytes))
        offsets = IntArray(blocks.toInt() + 1) { catalog.int() }
        require(offsets.first() == 24 && offsets.last() == directory)
        for (i in 1..offsets.lastIndex) {
            require(offsets[i] > offsets[i - 1] && offsets[i] <= directory)
        }
        anchors = Array(groups) { catalog.bytes(catalog.number()) }
        val presetBytes = catalog.int()
        require(presetBytes in 0..32768)
        seed = catalog.bytes(presetBytes)
    }

    private fun read(offset: Int, size: Int): ByteArray {
        require(offset >= 0 && size > 0 && offset.toLong() + size <= length)
        val buffer = ByteBuffer.allocate(size)
        while (buffer.hasRemaining()) {
            check(channel.read(buffer, base + offset + buffer.position()) > 0) { "Truncated dictionary" }
        }
        return buffer.array()
    }

    private fun inflate(data: ByteArray, start: Int, size: Int, preset: ByteArray? = null): ByteArray {
        val inflater = Inflater()
        try {
            inflater.setInput(data, start, data.size - start)
            val result = ByteArray(size)
            var position = 0
            var seeded = false
            while (position < size) {
                val n = inflater.inflate(result, position, size - position)
                if (n == 0 && !seeded && inflater.needsDictionary() && preset != null) {
                    inflater.setDictionary(preset)
                    seeded = true
                    continue
                }
                check(n > 0) { "Incomplete dictionary block" }
                position += n
            }
            check(inflater.finished() && inflater.remaining == 0) { "Invalid dictionary block" }
            return result
        } finally {
            inflater.end()
        }
    }

    private fun block(index: Int): ByteArray {
        cache[index]?.let { return it }
        val length = offsets[index + 1] - offsets[index]
        require(length in 5..(9 shl 20))
        val bytes = read(offsets[index], length)
        val size = ByteBuffer.wrap(bytes).int
        require(size in 1..(8 shl 20))
        val decoded = inflate(bytes, 4, size, if (index >= anchors.size) seed else null)
        if (size <= cacheBytes) {
            val iterator = cache.entries.iterator()
            while (cacheSize + size > cacheBytes) {
                cacheSize -= iterator.next().value.size
                iterator.remove()
            }
            cache[index] = decoded
            cacheSize += size
        }
        return decoded
    }

    // Same unsigned UTF-8 order as SQLite BINARY, including supplementary CJK characters.
    // A return value of zero means that the entire query matched the start of the term.
    private fun compare(term: ByteArray, size: Int, query: ByteArray): Int {
        for (i in 0 until minOf(size, query.size)) {
            val diff = (term[i].toInt() and 255) - (query[i].toInt() and 255)
            if (diff != 0) return diff
        }
        return if (size < query.size) -1 else 0
    }

    private fun firstBlock(query: ByteArray): Int {
        var low = 0
        var high = anchors.size
        while (low < high) {
            val mid = (low + high) ushr 1
            val term = anchors[mid]
            val diff = compare(term, term.size, query)
            if (diff < 0 || (diff == 0 && term.size == query.size)) low = mid + 1 else high = mid
        }
        return maxOf(0, low - 1)
    }

    fun find(key: String): Results {
        if (key.isEmpty()) return Results(false, emptyList())
        val query = key.toByteArray(Charsets.UTF_8)
        val ids = LinkedHashSet<Int>()
        val prefixes = mutableMapOf<Int, String>()
        var exact = false
        var term = ByteArray(64)
        search@ for (b in firstBlock(query) until anchors.size) {
            val bytes = block(b)
            val input = Reader(bytes)
            val count = input.int()
            require(count in 1..((bytes.size - 4) / 6))
            input.skip(count * 4)
            var size = 0
            for (row in 0 until count) {
                val shared = input.number()
                val suffix = input.number()
                require(shared <= size && suffix <= bytes.size - shared)
                size = shared + suffix
                if (size > term.size) term = term.copyOf(size)
                input.copy(term, shared, suffix)
                val order = compare(term, size, query)
                if (order < 0) continue
                if (order > 0 || (exact && size != query.size)) break@search
                exact = size == query.size
                var id = 0
                for (lane in 0..3) {
                    id = (id shl 8) or (bytes[4 + lane * count + row].toInt() and 255)
                }
                require(id in 0 until senseCount)
                if (ids.add(id) && !exact) prefixes[id] = String(term, 0, size, Charsets.UTF_8)
                if (!exact && ids.size == prefixWindow) break@search
            }
            // The writer never splits the posting list for a single term.
            if (exact) break
        }
        // In the combined file, earlier ordinals include the curated headwords.
        // Inspect a bounded window of postings, still decode at most five suggestions.
        val selected = if (!exact && ids.size > 5) ids.sorted().take(5) else ids
        return Results(exact, selected.map { id ->
            val result = sense(id)
            if (!exact && result.isReverse(prefixes.getValue(id))) result.reverseCandidate() else result
        })
    }

    private fun sense(id: Int): Sense {
        val input = Reader(block(anchors.size + id / sensesPerBlock))
        repeat(id % sensesPerBlock) { input.skip(input.number()) }
        val fields = String(input.bytes(input.number()), Charsets.UTF_8).split('\u0000')
        require(fields.size == 8)
        return Sense(fields[0], fields[1], fields[2], fields[3], fields[4], fields[5], fields[6], fields[7])
    }

    override fun close() {
        cache.clear()
        cacheSize = 0
        channel.close()
    }

    private class Reader(private val data: ByteArray) {
        private var pos = 0

        fun int(): Int {
            val n = ByteBuffer.wrap(data, pos, 4).int
            pos += 4
            return n
        }

        fun number(): Int {
            var answer = 0
            for (shift in 0..28 step 7) {
                val value = data[pos++].toInt() and 255
                require(shift < 28 || value < 8)
                answer = answer or ((value and 127) shl shift)
                if (value < 128) return answer
            }
            error("Invalid variable-length integer")
        }

        fun skip(count: Int) {
            require(count in 0..(data.size - pos))
            pos += count
        }

        fun bytes(count: Int): ByteArray {
            val start = pos
            skip(count)
            return data.copyOfRange(start, pos)
        }

        fun copy(dest: ByteArray, offset: Int, count: Int) {
            val start = pos
            skip(count)
            System.arraycopy(data, start, dest, offset, count)
        }
    }
}
