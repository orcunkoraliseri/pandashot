package org.pandashot.android.core

import android.content.Context
import android.net.Uri
import java.io.ByteArrayOutputStream
import java.io.Closeable
import java.io.File
import java.io.FileInputStream
import java.io.InputStream
import java.io.RandomAccessFile
import java.nio.ByteBuffer
import java.nio.channels.FileChannel
import java.util.zip.Inflater
import kotlin.math.abs
import kotlin.math.max

data class ExtractedPdfText(
    val text: String,
    val wordCount: Int,
) {
    val hasText: Boolean get() = wordCount > 0 && text.isNotBlank()
}

internal interface PdfByteSource : Closeable {
    val size: Long
    fun readSlice(offset: Long, length: Int): ByteArray
}

private class ByteArrayPdfSource(private val bytes: ByteArray) : PdfByteSource {
    override val size: Long = bytes.size.toLong()

    override fun readSlice(offset: Long, length: Int): ByteArray {
        if (offset < 0L || length <= 0 || offset >= size) return ByteArray(0)
        val start = offset.toInt()
        val end = (offset + length.toLong()).coerceAtMost(size).toInt()
        return bytes.copyOfRange(start, end)
    }

    override fun close() = Unit
}

private class FileChannelPdfSource(
    private val channel: FileChannel,
    private val closer: Closeable,
) : PdfByteSource {
    override val size: Long = channel.size()

    override fun readSlice(offset: Long, length: Int): ByteArray {
        if (offset < 0L || length <= 0 || offset >= size) return ByteArray(0)
        val toRead = (size - offset).coerceAtMost(length.toLong()).toInt()
        val buf = ByteArray(toRead)
        val bb = ByteBuffer.wrap(buf)
        var pos = offset
        while (bb.hasRemaining()) {
            val n = channel.read(bb, pos)
            if (n <= 0) break
            pos += n
        }
        val readTotal = bb.position()
        return if (readTotal == buf.size) buf else buf.copyOf(readTotal)
    }

    override fun close() {
        runCatching { closer.close() }
    }
}

/**
 * Extracts the invisible searchable text layer written by PandaShot's PDF engine.
 *
 * Reads only the trailer, xref table, page/font dicts, `/ToUnicode` CMap, and `/Contents` stream
 * via seekable [FileChannel] slices so large image streams are never loaded into memory, caps
 * compressed and inflated stream sizes against zlib bombs, supports BMP and surrogate-pair
 * UTF-16BE CMap entries (EN/TR/FR and beyond), and reconstructs reading-order line breaks.
 */
object PdfTextExtractor {

    private const val MAX_XREF_BYTES = 262_144
    private const val MAX_HEADER_BYTES = 4_096
    private const val MAX_COMPRESSED_STREAM_BYTES = 4 * 1024 * 1024
    private const val MAX_INFLATED_BYTES = 8 * 1024 * 1024
    private const val MAX_FALLBACK_STREAM_BYTES = 24 * 1024 * 1024

    private val XREF_ENTRY_RE = Regex("""^(\d{10}) \d{5} ([nf])""")
    private val FONT_REF_RE = Regex("""/Font\s*<<[^>]*/F0\s+(\d+)\s+0\s+R""")
    private val CONTENTS_REF_RE = Regex("""/Contents\s+(\d+)\s+0\s+R""")
    private val TO_UNICODE_REF_RE = Regex("""/ToUnicode\s+(\d+)\s+0\s+R""")
    private val LENGTH_RE = Regex("""/Length\s+(\d+)""")
    private val BFCHAR_RE = Regex("""<([0-9A-Fa-f]{4})>\s*<([0-9A-Fa-f]+)>""")
    private val WORD_TJ_RE = Regex(
        """BT\s+3\s+Tr\s+/F0\s+1\s+Tf\s+([-0-9.]+)\s+0\s+0\s+([-0-9.]+)\s+([-0-9.]+)\s+([-0-9.]+)\s+Tm\s+<([0-9A-Fa-f]+)>\s+Tj\s+ET"""
    )

    fun extractFromUri(context: Context, uri: Uri, shotId: String? = null): ExtractedPdfText {
        val effectiveId = ActiveShotRegistry.resolveShotId(shotId, uri)
        return ActiveShotRegistry.withShotLock(effectiveId) {
            val readUri = effectiveId?.let { ActiveShotRegistry.current(it)?.uri } ?: uri
            val fdResult = runCatching {
                context.contentResolver.openFileDescriptor(readUri, "r")?.use { pfd ->
                    val fis = FileInputStream(pfd.fileDescriptor)
                    try {
                        val channel = fis.channel
                        val fileSize = runCatching { channel.size() }.getOrDefault(-1L)
                        if (fileSize <= 0L) return@use null
                        FileChannelPdfSource(channel, fis).use { source ->
                            extractFromSource(source)
                        }
                    } finally {
                        runCatching { fis.close() }
                    }
                }
            }.getOrNull()
            if (fdResult != null) return@withShotLock fdResult

            val cappedBytes = runCatching {
                context.contentResolver.openInputStream(readUri)?.use { inp ->
                    readStreamCapped(inp, MAX_FALLBACK_STREAM_BYTES)
                }
            }.getOrNull() ?: return@withShotLock ExtractedPdfText("", 0)
            extractFromBytes(cappedBytes)
        }
    }

    fun extractFromFile(file: File): ExtractedPdfText {
        if (!file.isFile || file.length() < 32L) return ExtractedPdfText("", 0)
        return runCatching {
            val raf = RandomAccessFile(file, "r")
            FileChannelPdfSource(raf.channel, raf).use { source ->
                extractFromSource(source)
            }
        }.getOrDefault(ExtractedPdfText("", 0))
    }

    fun extractFromBytes(pdfBytes: ByteArray): ExtractedPdfText {
        if (pdfBytes.size < 32) return ExtractedPdfText("", 0)
        return ByteArrayPdfSource(pdfBytes).use { source ->
            extractFromSource(source)
        }
    }

    private fun extractFromSource(source: PdfByteSource): ExtractedPdfText {
        if (source.size < 32L) return ExtractedPdfText("", 0)
        return runCatching {
            val offsets = parseXrefOffsets(source)
            if (offsets.isEmpty()) return ExtractedPdfText("", 0)

            val pageHeader = readObjectHeader(source, offsets, 3) ?: return ExtractedPdfText("", 0)
            val contentsId = CONTENTS_REF_RE.find(pageHeader)?.groupValues?.get(1)?.toIntOrNull()
                ?: 4
            val fontId = FONT_REF_RE.find(pageHeader)?.groupValues?.get(1)?.toIntOrNull()
                ?: return ExtractedPdfText("", 0)

            val fontHeader = readObjectHeader(source, offsets, fontId)
                ?: return ExtractedPdfText("", 0)
            val toUnicodeId = TO_UNICODE_REF_RE.find(fontHeader)?.groupValues?.get(1)?.toIntOrNull()
                ?: return ExtractedPdfText("", 0)

            val cmapBytes = readObjectStream(source, offsets, toUnicodeId)
                ?: return ExtractedPdfText("", 0)
            val gidMap = parseToUnicodeCMap(String(cmapBytes, Charsets.ISO_8859_1))
            if (gidMap.isEmpty()) return ExtractedPdfText("", 0)

            val contentBytes = readObjectStream(source, offsets, contentsId)
                ?: return ExtractedPdfText("", 0)
            val contentText = String(contentBytes, Charsets.ISO_8859_1)

            reconstructText(contentText, gidMap)
        }.getOrDefault(ExtractedPdfText("", 0))
    }

    private fun readStreamCapped(input: InputStream, maxBytes: Int): ByteArray? {
        val out = ByteArrayOutputStream(8192)
        val buf = ByteArray(8192)
        var total = 0
        while (true) {
            val n = input.read(buf)
            if (n < 0) break
            if (n == 0) continue
            total += n
            if (total > maxBytes) return null
            out.write(buf, 0, n)
        }
        return out.toByteArray()
    }

    private fun parseXrefOffsets(source: PdfByteSource): Map<Int, Long> {
        val tailLen = source.size.coerceAtMost(256L).toInt()
        val tailBytes = source.readSlice(source.size - tailLen, tailLen)
        val tail = String(tailBytes, Charsets.ISO_8859_1)
        val startXrefIdx = tail.lastIndexOf("startxref")
        if (startXrefIdx < 0) return emptyMap()
        val after = tail.substring(startXrefIdx + "startxref".length).trim()
        val xrefOffset = after.lineSequence().firstOrNull()?.trim()?.toLongOrNull()
            ?: return emptyMap()
        if (xrefOffset < 0L || xrefOffset >= source.size) return emptyMap()

        val xrefLen = (source.size - xrefOffset).coerceAtMost(MAX_XREF_BYTES.toLong()).toInt()
        val xrefStr = String(source.readSlice(xrefOffset, xrefLen), Charsets.ISO_8859_1)
        val lines = xrefStr.lines()
        if (lines.isEmpty() || lines[0].trim() != "xref") return emptyMap()

        val offsets = HashMap<Int, Long>()
        var i = 1
        while (i < lines.size) {
            val line = lines[i].trim()
            if (line.startsWith("trailer")) break
            val parts = line.split(Regex("""\s+"""))
            if (parts.size == 2) {
                val firstObj = parts[0].toIntOrNull()
                val count = parts[1].toIntOrNull()
                if (firstObj != null && count != null && count >= 0) {
                    i++
                    for (k in 0 until count) {
                        if (i >= lines.size) break
                        val m = XREF_ENTRY_RE.find(lines[i].trim())
                        if (m != null && m.groupValues[2] == "n") {
                            val off = m.groupValues[1].toLongOrNull()
                            if (off != null && off in 0L until source.size) {
                                offsets[firstObj + k] = off
                            }
                        }
                        i++
                    }
                    continue
                }
            }
            i++
        }
        return offsets
    }

    private fun readObjectHeader(
        source: PdfByteSource,
        offsets: Map<Int, Long>,
        objId: Int,
    ): String? {
        val start = offsets[objId] ?: return null
        val maxLen = (source.size - start).coerceAtMost(MAX_HEADER_BYTES.toLong()).toInt()
        if (maxLen <= 0) return null
        val snippet = String(source.readSlice(start, maxLen), Charsets.ISO_8859_1)
        val endObjIdx = snippet.indexOf("endobj")
        val streamIdx = snippet.indexOf("stream")
        val cut = when {
            streamIdx in 0 until (if (endObjIdx >= 0) endObjIdx else Int.MAX_VALUE) -> streamIdx
            endObjIdx >= 0 -> endObjIdx
            else -> snippet.length
        }
        return snippet.substring(0, cut)
    }

    private fun readObjectStream(
        source: PdfByteSource,
        offsets: Map<Int, Long>,
        objId: Int,
    ): ByteArray? {
        val start = offsets[objId] ?: return null
        val probeLen = (source.size - start).coerceAtMost(MAX_HEADER_BYTES.toLong()).toInt()
        if (probeLen <= 0) return null
        val probeBytes = source.readSlice(start, probeLen)
        val probe = String(probeBytes, Charsets.ISO_8859_1)
        val streamRel = probe.indexOf("stream")
        if (streamRel < 0) return null
        val dictText = probe.substring(0, streamRel)
        val length = LENGTH_RE.find(dictText)?.groupValues?.get(1)?.toIntOrNull() ?: return null
        if (length < 0) return null

        val isFlate = dictText.contains("/FlateDecode")
        val maxRaw = if (isFlate) MAX_COMPRESSED_STREAM_BYTES else MAX_INFLATED_BYTES
        if (length > maxRaw) return null

        var dataStart = start + streamRel + "stream".length
        val lineEndProbe = source.readSlice(dataStart, 2)
        if (lineEndProbe.isNotEmpty() && lineEndProbe[0] == '\r'.code.toByte()) {
            dataStart++
            if (lineEndProbe.size > 1 && lineEndProbe[1] == '\n'.code.toByte()) {
                dataStart++
            }
        } else if (lineEndProbe.isNotEmpty() && lineEndProbe[0] == '\n'.code.toByte()) {
            dataStart++
        }
        if (dataStart + length.toLong() > source.size) return null

        val raw = source.readSlice(dataStart, length)
        if (raw.size != length) return null
        return if (isFlate) {
            inflateZlib(raw, MAX_INFLATED_BYTES)
        } else {
            raw
        }
    }

    private fun inflateZlib(compressed: ByteArray, maxBytes: Int): ByteArray? {
        val inflater = Inflater()
        return try {
            inflater.setInput(compressed)
            val initCap = (compressed.size * 2).coerceIn(1024, 65_536)
            val out = ByteArrayOutputStream(initCap)
            val buf = ByteArray(4096)
            var total = 0
            while (!inflater.finished()) {
                val n = inflater.inflate(buf)
                if (n <= 0) {
                    if (inflater.needsInput() || inflater.needsDictionary()) break
                } else {
                    total += n
                    if (total > maxBytes) return null
                    out.write(buf, 0, n)
                }
            }
            out.toByteArray()
        } catch (_: Throwable) {
            null
        } finally {
            inflater.end()
        }
    }

    private fun parseToUnicodeCMap(cmap: String): Map<Int, String> {
        val map = HashMap<Int, String>()
        for (match in BFCHAR_RE.findAll(cmap)) {
            val gid = match.groupValues[1].toIntOrNull(16) ?: continue
            val utf16Hex = match.groupValues[2]
            val decoded = decodeUtf16BeHex(utf16Hex) ?: continue
            map[gid] = decoded
        }
        return map
    }

    private fun decodeUtf16BeHex(hex: String): String? {
        if (hex.length < 4 || hex.length % 4 != 0) return null
        val units = CharArray(hex.length / 4)
        for (i in units.indices) {
            val codeUnit = hex.substring(i * 4, i * 4 + 4).toIntOrNull(16) ?: return null
            units[i] = codeUnit.toChar()
        }
        return String(units)
    }

    private fun reconstructText(content: String, gidMap: Map<Int, String>): ExtractedPdfText {
        val sb = StringBuilder()
        var wordCount = 0
        var prevY = Double.NaN
        var prevX = Double.NaN
        var prevH = 0.0

        for (m in WORD_TJ_RE.findAll(content)) {
            val h = m.groupValues[2].toDoubleOrNull() ?: 0.0
            val x = m.groupValues[3].toDoubleOrNull() ?: 0.0
            val y = m.groupValues[4].toDoubleOrNull() ?: 0.0
            val hex = m.groupValues[5]
            if (hex.length < 4 || hex.length % 4 != 0) continue

            val word = StringBuilder(hex.length / 4)
            var idx = 0
            while (idx + 4 <= hex.length) {
                val gid = hex.substring(idx, idx + 4).toIntOrNull(16)
                if (gid != null) {
                    gidMap[gid]?.let { word.append(it) }
                }
                idx += 4
            }
            val cleaned = word.toString().trim()
            if (cleaned.isEmpty()) continue

            if (wordCount > 0) {
                val lineThreshold = max(h, prevH).coerceAtLeast(4.0) * 0.6
                val newLine = abs(y - prevY) > lineThreshold || x < prevX - 2.0
                sb.append(if (newLine) '\n' else ' ')
            }
            sb.append(cleaned)
            wordCount++
            prevY = y
            prevX = x
            prevH = h
        }
        return ExtractedPdfText(sb.toString(), wordCount)
    }
}
