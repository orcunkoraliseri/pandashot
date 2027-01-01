package org.pandashot.android

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.pandashot.android.core.ScreenshotCandidate
import org.pandashot.android.core.ScreenshotsFolderHelper

class ScreenshotsFolderHelperTest {

    @Test
    fun picksNewestSupportedScreenshotAndSkipsNoise() {
        val candidates = listOf(
            ScreenshotCandidate("1", ".pending-123-Screenshot.png", "image/png", 2048, 9000L),
            ScreenshotCandidate("2", "Subfolder", "vnd.android.document/directory", 0, 9500L),
            ScreenshotCandidate("3", "notes.pdf", "application/pdf", 5000, 9200L),
            ScreenshotCandidate("4", "empty.png", "image/png", 0, 8800L),
            ScreenshotCandidate("5", "Screenshot_20270101-180000.png", "image/png", 12000, 5000L),
            ScreenshotCandidate("6", "Screenshot_20270101-181500.jpg", "image/jpeg", 15000, 7000L),
            ScreenshotCandidate("7", "clip.mp4", "video/mp4", 40000, 9900L),
        )

        val picked = ScreenshotsFolderHelper.pickNewestCandidate(candidates)
        assertEquals("6", picked?.documentId)
        assertEquals("Screenshot_20270101-181500.jpg", picked?.displayName)
    }

    @Test
    fun tieBreaksSameTimestampByFilenameDescending() {
        val candidates = listOf(
            ScreenshotCandidate("a", "Screenshot_20270101-180100.png", "image/png", 1000, 5000L),
            ScreenshotCandidate("b", "Screenshot_20270101-180200.png", "image/png", 1000, 5000L),
        )

        val picked = ScreenshotsFolderHelper.pickNewestCandidate(candidates)
        assertEquals("b", picked?.documentId)
    }

    @Test
    fun supportsExtensionFallbackAndRejectsUnsupported() {
        val fallbackExt = ScreenshotCandidate("1", "Capture.WEBP", "application/octet-stream", -1, 100L)
        assertTrue(ScreenshotsFolderHelper.isSupportedScreenshotCandidate(fallbackExt))

        val hidden = ScreenshotCandidate("2", ".hidden.png", "image/png", 500, 200L)
        assertFalse(ScreenshotsFolderHelper.isSupportedScreenshotCandidate(hidden))

        val txt = ScreenshotCandidate("3", "readme.txt", "text/plain", 500, 200L)
        assertFalse(ScreenshotsFolderHelper.isSupportedScreenshotCandidate(txt))

        assertNull(ScreenshotsFolderHelper.pickNewestCandidate(listOf(hidden, txt)))
    }

    @Test
    fun cleansTitleAndFormatsFolderLabel() {
        assertEquals("Screen", ScreenshotsFolderHelper.cleanScreenshotTitle("Screenshot_20270101-183000.png"))
        assertEquals("Screen", ScreenshotsFolderHelper.cleanScreenshotTitle("Screenshot_2027-01-01-18-30-00.png"))
        assertEquals("Chrome", ScreenshotsFolderHelper.cleanScreenshotTitle("Screenshot_20270101_183000_Chrome.jpg"))
        assertEquals("Chrome", ScreenshotsFolderHelper.cleanScreenshotTitle("Screenshot_2027-01-01-18-30-00_com.android.chrome.png"))
        assertEquals("Receipt", ScreenshotsFolderHelper.cleanScreenshotTitle("Receipt.JPG"))
        assertEquals("Screen", ScreenshotsFolderHelper.cleanScreenshotTitle(".png"))
        assertEquals("Screen", ScreenshotsFolderHelper.cleanScreenshotTitle("Screenshot (Jan 1, 2027 6-14-16 PM)"))
        assertEquals("Screen", ScreenshotsFolderHelper.cleanScreenshotTitle("Screenshot (15 Mar 2027 09:05:12)"))
        assertEquals("Screen", ScreenshotsFolderHelper.cleanScreenshotTitle("Screenshot 2027-01-01 at 18.14.16.png"))
        assertEquals("Screen", ScreenshotsFolderHelper.cleanScreenshotTitle("Screenshot"))
        assertEquals("Screen", ScreenshotsFolderHelper.cleanScreenshotTitle("Ekran görüntüsü"))
        assertEquals("Screen", ScreenshotsFolderHelper.cleanScreenshotTitle("Ekran görüntüsü_20270101-183000.png"))
        assertEquals("Screen", ScreenshotsFolderHelper.cleanScreenshotTitle("Ekran görüntüsü (1 Oca 2027 18-14-16)"))
        assertEquals("Chrome", ScreenshotsFolderHelper.cleanScreenshotTitle("Ekran görüntüsü_20270101_183000_Chrome.png"))
        assertEquals("Screen", ScreenshotsFolderHelper.cleanScreenshotTitle("Capture d'écran"))
        assertEquals("Screen", ScreenshotsFolderHelper.cleanScreenshotTitle("Capture d'écran_2027-01-01-18-30-00.png"))
        assertEquals("Screen", ScreenshotsFolderHelper.cleanScreenshotTitle("Capture d’écran (1 janv. 2027 18-14-16)"))
        assertEquals(
            "Chrome",
            ScreenshotsFolderHelper.cleanScreenshotTitle("Capture d'écran_20270101_183000_com.android.chrome.png"),
        )
        assertEquals("London Receipt", ScreenshotsFolderHelper.cleanScreenshotTitle("London Receipt"))
        assertEquals("Pictures/Screenshots", ScreenshotsFolderHelper.formatFolderLabel("primary:Pictures/Screenshots"))
        assertEquals("DCIM/Screenshots", ScreenshotsFolderHelper.formatFolderLabel("DCIM/Screenshots/"))
        assertEquals("", ScreenshotsFolderHelper.formatFolderLabel(null))
    }

    @Test
    fun picksOemDefaultScreenshotsFolder() {
        assertEquals("DCIM/Screenshots", ScreenshotsFolderHelper.preferredScreenshotsRelativePath("samsung", "samsung"))
        assertEquals("DCIM/Screenshots", ScreenshotsFolderHelper.preferredScreenshotsRelativePath("Xiaomi", "Redmi"))
        assertEquals("DCIM/Screenshots", ScreenshotsFolderHelper.preferredScreenshotsRelativePath("Xiaomi", "POCO"))
        assertEquals("Pictures/Screenshots", ScreenshotsFolderHelper.preferredScreenshotsRelativePath("Google", "google"))
        assertEquals("Pictures/Screenshots", ScreenshotsFolderHelper.preferredScreenshotsRelativePath("motorola", "motorola"))
        assertEquals("Pictures/Screenshots", ScreenshotsFolderHelper.preferredScreenshotsRelativePath("", ""))

        assertTrue(
            ScreenshotsFolderHelper.defaultScreenshotsInitialUriString("samsung", "samsung")
                .endsWith("primary%3ADCIM%2FScreenshots")
        )
        assertTrue(
            ScreenshotsFolderHelper.defaultScreenshotsInitialUriString("Google", "google")
                .endsWith("primary%3APictures%2FScreenshots")
        )
    }

    @Test
    fun computesSafePermissionReleaseFlags() {
        val read = 1
        val write = 2
        val both = read or write
        assertEquals(0, ScreenshotsFolderHelper.computeReleaseFlags(null, "content://b", read, true, read))
        assertEquals(read, ScreenshotsFolderHelper.computeReleaseFlags("content://a", "content://b", read, true, read))
        assertEquals(0, ScreenshotsFolderHelper.computeReleaseFlags("content://a", "content://a", read, true, read))
        assertEquals(write, ScreenshotsFolderHelper.computeReleaseFlags("content://a", "content://a", both, true, read))
        assertEquals(both, ScreenshotsFolderHelper.computeReleaseFlags("content://a", "content://a", both, false, read))
    }
}
