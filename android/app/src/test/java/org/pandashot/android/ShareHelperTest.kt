package org.pandashot.android

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.pandashot.android.core.AppRuntime
import org.pandashot.android.core.ExportFormat
import org.pandashot.android.core.ShareHelper
import java.io.File
import java.nio.file.Files

class ShareHelperTest {

    @Test
    fun stripsPdfExtensionForEmailSubject() {
        assertEquals("London Receipt", ShareHelper.shareSubject("London Receipt.pdf"))
        assertEquals("Screen 2027-01-01 17.46", ShareHelper.shareSubject("Screen 2027-01-01 17.46.PDF"))
        assertEquals("Notes", ShareHelper.shareSubject("Notes"))
        assertEquals("PandaShot", ShareHelper.shareSubject("   "))
    }

    @Test
    fun buildsSafeExportFilenamesForAllFormats() {
        assertEquals(
            "Screen 2027-01-01 17.46.pdf",
            ShareHelper.exportFileName("Screen 2027-01-01 17.46.pdf", ExportFormat.PDF),
        )
        assertEquals(
            "Screen 2027-01-01 17.46.png",
            ShareHelper.exportFileName("Screen 2027-01-01 17.46.pdf", ExportFormat.PNG),
        )
        assertEquals(
            "Screen 2027-01-01 17.46.jpg",
            ShareHelper.exportFileName("Screen 2027-01-01 17.46.pdf", ExportFormat.JPEG),
        )
        assertEquals(
            "a_b_c.pdf",
            ShareHelper.exportFileName("a/b\\c.pdf", ExportFormat.PDF),
        )
        assertEquals(
            "PandaShot.png",
            ShareHelper.exportFileName("..pdf", ExportFormat.PNG),
        )
    }

    @Test
    fun pruneExpiredExportDirsKeepsRecentAndDeletesOld() {
        val root = Files.createTempDirectory("ps_exports_test_").toFile()
        try {
            val now = 1_800_000_000_000L
            val freshDir = File(root, "s_fresh").apply { mkdirs() }
            val freshFile = File(freshDir, "recent.pdf").apply { writeText("ok") }
            freshDir.setLastModified(now - 60L * 60L * 1000L)
            freshFile.setLastModified(now - 60L * 60L * 1000L)

            val oldDir = File(root, "s_old").apply { mkdirs() }
            val oldFile = File(oldDir, "stale.pdf").apply { writeText("old") }
            oldDir.setLastModified(now - 25L * 60L * 60L * 1000L)
            oldFile.setLastModified(now - 25L * 60L * 60L * 1000L)

            val deleted = AppRuntime.pruneExpiredExportDirs(root, nowMs = now)
            assertEquals(1, deleted)
            assertTrue(freshDir.isDirectory)
            assertTrue(freshFile.isFile)
            assertFalse(oldDir.exists())
        } finally {
            root.deleteRecursively()
        }
    }
}
