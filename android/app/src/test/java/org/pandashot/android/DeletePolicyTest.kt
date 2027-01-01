package org.pandashot.android

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.pandashot.android.core.DeletePolicy
import org.pandashot.android.core.ShotSource

class DeletePolicyTest {

    @Test
    fun usesExplicitConfirmOnAndroid10AndTrashOnAndroid11Plus() {
        assertFalse(DeletePolicy.useMediaStoreTrash(29))
        assertTrue(DeletePolicy.useMediaStoreTrash(30))
        assertTrue(DeletePolicy.useMediaStoreTrash(35))
    }

    @Test
    fun allowsMediaStoreTrashOnlyForOwnedMediaStoreOnApi30Plus() {
        assertFalse(DeletePolicy.canMoveToMediaStoreTrash(29, ShotSource.MEDIA_STORE))
        assertFalse(DeletePolicy.canMoveToMediaStoreTrash(29, ShotSource.SAF_TREE))
        assertFalse(DeletePolicy.canMoveToMediaStoreTrash(29, ShotSource.UNSAVED))

        assertTrue(DeletePolicy.canMoveToMediaStoreTrash(30, ShotSource.MEDIA_STORE))
        assertFalse(DeletePolicy.canMoveToMediaStoreTrash(30, ShotSource.SAF_TREE))
        assertFalse(DeletePolicy.canMoveToMediaStoreTrash(30, ShotSource.UNSAVED))

        assertTrue(DeletePolicy.canMoveToMediaStoreTrash(35, ShotSource.MEDIA_STORE))
        assertFalse(DeletePolicy.canMoveToMediaStoreTrash(35, ShotSource.SAF_TREE))
        assertFalse(DeletePolicy.canMoveToMediaStoreTrash(35, ShotSource.UNSAVED))
    }
}
