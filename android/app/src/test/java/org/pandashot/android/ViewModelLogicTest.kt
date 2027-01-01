package org.pandashot.android

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test
import org.pandashot.android.core.MediaStoreSaver
import org.pandashot.android.core.TransparentImageException
import org.pandashot.android.core.UiMessage
import java.io.IOException

class ViewModelLogicTest {

    @Test
    fun classifiesIngestErrorsDistinctly() {
        assertEquals(
            UiMessage.Res(R.string.error_transparency_unsupported),
            MainViewModel.classifyIngestError(TransparentImageException(), inSaveStage = false),
        )
        assertEquals(
            UiMessage.Res(R.string.error_out_of_memory),
            MainViewModel.classifyIngestError(OutOfMemoryError("heap"), inSaveStage = false),
        )
        assertEquals(
            UiMessage.Res(R.string.error_out_of_memory),
            MainViewModel.classifyIngestError(RuntimeException(OutOfMemoryError("nested")), inSaveStage = true),
        )
        assertEquals(
            UiMessage.Res(R.string.error_storage_failed),
            MainViewModel.classifyIngestError(IOException("ENOSPC"), inSaveStage = false),
        )
        assertEquals(
            UiMessage.Res(R.string.error_storage_failed),
            MainViewModel.classifyIngestError(IllegalStateException("save failed"), inSaveStage = true),
        )
        assertEquals(
            UiMessage.Res(R.string.error_invalid_image),
            MainViewModel.classifyIngestError(IllegalArgumentException("bad image"), inSaveStage = false),
        )
    }

    @Test
    fun shotIdentityNeverMatchesTwoNullShotIds() {
        assertFalse(
            MainViewModel.matchesShotIdentity(
                currentUri = "content://media/external/file/10",
                currentShotId = null,
                targetUri = "content://media/external/file/20",
                targetShotId = null,
            )
        )
        assertTrue(
            MainViewModel.matchesShotIdentity(
                currentUri = "content://media/external/file/10",
                currentShotId = null,
                targetUri = "content://media/external/file/10",
                targetShotId = null,
            )
        )
        assertTrue(
            MainViewModel.matchesShotIdentity(
                currentUri = "content://media/external/file/10",
                currentShotId = "shot-abc",
                targetUri = "content://media/external/file/99",
                targetShotId = "shot-abc",
            )
        )
        assertFalse(
            MainViewModel.matchesShotIdentity(
                currentUri = "content://media/external/file/10",
                currentShotId = "shot-abc",
                targetUri = "content://media/external/file/99",
                targetShotId = "shot-xyz",
            )
        )
    }

    @Test
    fun allocateNameAndInsertSkipsHiddenUnownedCollisions() {
        val tried = mutableListOf<String>()
        val (chosen, handle) = MediaStoreSaver.allocateNameAndInsert(
            existingNamesLower = setOf("screen 2026-12-31 18.30 2.pdf"),
            candidateForSuffix = { s ->
                if (s == 1) "Screen 2026-12-31 18.30.pdf" else "Screen 2026-12-31 18.30 $s.pdf"
            },
            tryInsert = { candidate ->
                tried.add(candidate)
                if (candidate == "Screen 2026-12-31 18.30.pdf" || candidate == "Screen 2026-12-31 18.30 3.pdf") {
                    null
                } else {
                    "uri:$candidate"
                }
            },
        )
        assertEquals("Screen 2026-12-31 18.30 4.pdf", chosen)
        assertEquals("uri:Screen 2026-12-31 18.30 4.pdf", handle)
        assertEquals(
            listOf(
                "Screen 2026-12-31 18.30.pdf",
                "Screen 2026-12-31 18.30 3.pdf",
                "Screen 2026-12-31 18.30 4.pdf",
            ),
            tried,
        )
    }

    @Test
    fun allocateNameAndInsertStopsAtMaxInsertRetries() {
        var attempts = 0
        try {
            MediaStoreSaver.allocateNameAndInsert<String>(
                existingNamesLower = emptySet(),
                candidateForSuffix = { s -> if (s == 1) "Shot.pdf" else "Shot $s.pdf" },
                tryInsert = {
                    attempts++
                    null
                },
                maxInsertRetries = 5,
            )
            fail("Expected IllegalStateException after maxInsertRetries")
        } catch (e: IllegalStateException) {
            assertEquals(5, attempts)
            assertTrue(e.message?.contains("collision retries") == true)
        }
    }

    @Test
    fun allocateNameAndInsertDoesNotRetryNonCollisionExceptions() {
        var attempts = 0
        try {
            MediaStoreSaver.allocateNameAndInsert<String>(
                existingNamesLower = emptySet(),
                candidateForSuffix = { s -> if (s == 1) "Shot.pdf" else "Shot $s.pdf" },
                tryInsert = {
                    attempts++
                    throw SecurityException("denied")
                },
                maxInsertRetries = 10,
            )
            fail("Expected SecurityException on first attempt")
        } catch (_: SecurityException) {
            assertEquals(1, attempts)
        }
    }
}
