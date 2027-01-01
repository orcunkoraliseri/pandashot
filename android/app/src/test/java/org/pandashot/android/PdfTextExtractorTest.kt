package org.pandashot.android

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.pandashot.android.core.PdfTextExtractor
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.RandomAccessFile
import java.util.zip.Deflater

class PdfTextExtractorTest {

    private fun flate(text: String): ByteArray {
        val raw = text.toByteArray(Charsets.ISO_8859_1)
        val deflater = Deflater()
        deflater.setInput(raw)
        deflater.finish()
        val out = ByteArrayOutputStream()
        val buf = ByteArray(1024)
        while (!deflater.finished()) {
            val n = deflater.deflate(buf)
            if (n > 0) out.write(buf, 0, n)
        }
        deflater.end()
        return out.toByteArray()
    }

    private fun buildMinimalPandaShotPdf(
        contentStream: String,
        cmapText: String?,
    ): ByteArray {
        val objects = mutableListOf<ByteArray>()
        objects.add("<< /Type /Catalog /Pages 2 0 R >>".toByteArray(Charsets.ISO_8859_1))
        objects.add("<< /Type /Pages /Kids [3 0 R] /Count 1 >>".toByteArray(Charsets.ISO_8859_1))
        if (cmapText != null) {
            objects.add(
                "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 360 800] /Resources << /XObject << /Im0 5 0 R >> /Font << /F0 7 0 R >> >> /Contents 4 0 R >>"
                    .toByteArray(Charsets.ISO_8859_1)
            )
        } else {
            objects.add(
                "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 360 800] /Resources << /XObject << /Im0 5 0 R >> >> /Contents 4 0 R >>"
                    .toByteArray(Charsets.ISO_8859_1)
            )
        }
        val contentBytes = contentStream.toByteArray(Charsets.ISO_8859_1)
        objects.add(makeStreamObj(null, contentBytes))
        // Dummy image stream object 5.
        objects.add(makeStreamObj("<< /Length 4 >>", byteArrayOf(1, 2, 3, 4)))

        if (cmapText != null) {
            val comp = flate(cmapText)
            objects.add(
                makeStreamObj(
                    "<< /Filter /FlateDecode /Length ${comp.size} >>",
                    comp,
                )
            )
            objects.add(
                "<< /Type /Font /Subtype /Type0 /ToUnicode 6 0 R >>".toByteArray(Charsets.ISO_8859_1)
            )
        }

        val out = ByteArrayOutputStream()
        out.write("%PDF-1.7\n".toByteArray(Charsets.ISO_8859_1))
        val offsets = IntArray(objects.size + 1)
        for (i in objects.indices) {
            offsets[i + 1] = out.size()
            out.write("${i + 1} 0 obj\n".toByteArray(Charsets.ISO_8859_1))
            out.write(objects[i])
            out.write("\nendobj\n".toByteArray(Charsets.ISO_8859_1))
        }
        val xrefOff = out.size()
        out.write("xref\n0 ${objects.size + 1}\n".toByteArray(Charsets.ISO_8859_1))
        out.write("0000000000 65535 f \n".toByteArray(Charsets.ISO_8859_1))
        for (i in 1..objects.size) {
            out.write(String.format("%010d 00000 n \n", offsets[i]).toByteArray(Charsets.ISO_8859_1))
        }
        out.write(
            "trailer\n<< /Size ${objects.size + 1} /Root 1 0 R >>\nstartxref\n$xrefOff\n%%EOF\n"
                .toByteArray(Charsets.ISO_8859_1)
        )
        return out.toByteArray()
    }

    private fun makeStreamObj(dict: String?, body: ByteArray): ByteArray {
        val out = ByteArrayOutputStream()
        val header = dict ?: "<< /Length ${body.size} >>"
        out.write(header.toByteArray(Charsets.ISO_8859_1))
        out.write("\nstream\n".toByteArray(Charsets.ISO_8859_1))
        out.write(body)
        out.write("\nendstream".toByteArray(Charsets.ISO_8859_1))
        return out.toByteArray()
    }

    @Test
    fun extractsEnglishTurkishFrenchLinesInReadingOrder() {
        // GID 1=İ(0130), 2=s(0073), 3=t(0074), 4=c(0063), 5=a(0061), 6=f(0066), 7=é(00E9), 8=4(0034), 9=2(0032)
        val cmap = """
            begincmap
            9 beginbfchar
            <0001> <0130>
            <0002> <0073>
            <0003> <0074>
            <0004> <0063>
            <0005> <0061>
            <0006> <0066>
            <0007> <00E9>
            <0008> <0034>
            <0009> <0032>
            endbfchar
            endcmap
        """.trimIndent()

        val content = """
            q
            360 0 0 800 0 0 cm
            /Im0 Do
            Q
            BT 3 Tr /F0 1 Tf 10 0 0 14 20 700 Tm <000100020003> Tj ET
            BT 3 Tr /F0 1 Tf 10 0 0 14 80 700 Tm <0004000500060007> Tj ET
            BT 3 Tr /F0 1 Tf 10 0 0 14 20 670 Tm <00080009> Tj ET
        """.trimIndent()

        val pdf = buildMinimalPandaShotPdf(content, cmap)
        val extracted = PdfTextExtractor.extractFromBytes(pdf)
        assertTrue(extracted.hasText)
        assertEquals(3, extracted.wordCount)
        assertEquals("İst café\n42", extracted.text)
    }

    @Test
    fun returnsEmptyForImageOnlyOrCorruptPdf() {
        val imageOnly = buildMinimalPandaShotPdf("q\n360 0 0 800 0 0 cm\n/Im0 Do\nQ\n", null)
        val res1 = PdfTextExtractor.extractFromBytes(imageOnly)
        assertFalse(res1.hasText)
        assertEquals(0, res1.wordCount)
        assertEquals("", res1.text)

        val res2 = PdfTextExtractor.extractFromBytes("not a pdf".toByteArray())
        assertFalse(res2.hasText)
        assertEquals(0, res2.wordCount)
    }

    @Test
    fun extractsTextFromSparsePdfOver105MbWithoutLoadingImage() {
        val cmap = """
            begincmap
            3 beginbfchar
            <0001> <0048>
            <0002> <0069>
            <0003> <0021>
            endbfchar
            endcmap
        """.trimIndent()
        val compCmap = flate(cmap)
        val contentBytes = "BT 3 Tr /F0 1 Tf 10 0 0 14 20 700 Tm <000100020003> Tj ET"
            .toByteArray(Charsets.ISO_8859_1)
        val imageLen = 110L * 1024L * 1024L
        val tempPdf = File.createTempFile("pandashot_sparse_", ".pdf")
        try {
            RandomAccessFile(tempPdf, "rw").use { raf ->
                val offsets = LongArray(8)
                fun writeAscii(s: String) = raf.write(s.toByteArray(Charsets.ISO_8859_1))

                writeAscii("%PDF-1.7\n")
                offsets[1] = raf.filePointer
                writeAscii("1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")
                offsets[2] = raf.filePointer
                writeAscii("2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n")
                offsets[3] = raf.filePointer
                writeAscii(
                    "3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 360 800] " +
                        "/Resources << /XObject << /Im0 5 0 R >> /Font << /F0 7 0 R >> >> " +
                        "/Contents 4 0 R >>\nendobj\n"
                )
                offsets[4] = raf.filePointer
                writeAscii("4 0 obj\n<< /Length ${contentBytes.size} >>\nstream\n")
                raf.write(contentBytes)
                writeAscii("\nendstream\nendobj\n")
                offsets[5] = raf.filePointer
                writeAscii("5 0 obj\n<< /Length $imageLen >>\nstream\n")
                raf.seek(raf.filePointer + imageLen)
                writeAscii("\nendstream\nendobj\n")
                offsets[6] = raf.filePointer
                writeAscii("6 0 obj\n<< /Filter /FlateDecode /Length ${compCmap.size} >>\nstream\n")
                raf.write(compCmap)
                writeAscii("\nendstream\nendobj\n")
                offsets[7] = raf.filePointer
                writeAscii("7 0 obj\n<< /Type /Font /Subtype /Type0 /ToUnicode 6 0 R >>\nendobj\n")

                val xrefOff = raf.filePointer
                writeAscii("xref\n0 8\n0000000000 65535 f \n")
                for (i in 1..7) {
                    writeAscii(String.format("%010d 00000 n \n", offsets[i]))
                }
                writeAscii("trailer\n<< /Size 8 /Root 1 0 R >>\nstartxref\n$xrefOff\n%%EOF\n")
            }

            assertTrue(tempPdf.length() > 105L * 1024L * 1024L)
            val extracted = PdfTextExtractor.extractFromFile(tempPdf)
            assertTrue(extracted.hasText)
            assertEquals(1, extracted.wordCount)
            assertEquals("Hi!", extracted.text)
        } finally {
            tempPdf.delete()
        }
    }

    @Test
    fun rejectsHighlyCompressedZlibBombStream() {
        val rawHuge = ByteArray(12 * 1024 * 1024) { ' '.code.toByte() }
        val deflater = Deflater()
        deflater.setInput(rawHuge)
        deflater.finish()
        val compOut = ByteArrayOutputStream()
        val buf = ByteArray(4096)
        while (!deflater.finished()) {
            val n = deflater.deflate(buf)
            if (n > 0) compOut.write(buf, 0, n)
        }
        deflater.end()
        val bombBytes = compOut.toByteArray()
        assertTrue(bombBytes.size < 64 * 1024)

        val cmap = "begincmap\n1 beginbfchar\n<0001> <0041>\nendbfchar\nendcmap"
        val compCmap = flate(cmap)
        val objs = listOf(
            "<< /Type /Catalog /Pages 2 0 R >>".toByteArray(Charsets.ISO_8859_1),
            "<< /Type /Pages /Kids [3 0 R] /Count 1 >>".toByteArray(Charsets.ISO_8859_1),
            "<< /Type /Page /Parent 2 0 R /Resources << /XObject << /Im0 5 0 R >> /Font << /F0 7 0 R >> >> /Contents 4 0 R >>"
                .toByteArray(Charsets.ISO_8859_1),
            makeStreamObj("<< /Filter /FlateDecode /Length ${bombBytes.size} >>", bombBytes),
            makeStreamObj("<< /Length 4 >>", byteArrayOf(1, 2, 3, 4)),
            makeStreamObj("<< /Filter /FlateDecode /Length ${compCmap.size} >>", compCmap),
            "<< /Type /Font /Subtype /Type0 /ToUnicode 6 0 R >>".toByteArray(Charsets.ISO_8859_1),
        )
        val out = ByteArrayOutputStream()
        out.write("%PDF-1.7\n".toByteArray(Charsets.ISO_8859_1))
        val offsets = IntArray(objs.size + 1)
        for (i in objs.indices) {
            offsets[i + 1] = out.size()
            out.write("${i + 1} 0 obj\n".toByteArray(Charsets.ISO_8859_1))
            out.write(objs[i])
            out.write("\nendobj\n".toByteArray(Charsets.ISO_8859_1))
        }
        val xrefOff = out.size()
        out.write("xref\n0 ${objs.size + 1}\n0000000000 65535 f \n".toByteArray(Charsets.ISO_8859_1))
        for (i in 1..objs.size) {
            out.write(String.format("%010d 00000 n \n", offsets[i]).toByteArray(Charsets.ISO_8859_1))
        }
        out.write("trailer\n<< /Size ${objs.size + 1} /Root 1 0 R >>\nstartxref\n$xrefOff\n%%EOF\n".toByteArray(Charsets.ISO_8859_1))

        val res = PdfTextExtractor.extractFromBytes(out.toByteArray())
        assertFalse(res.hasText)
        assertEquals(0, res.wordCount)
    }
}
