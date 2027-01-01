package org.pandashot.android.core

enum class ShotSource {
    MEDIA_STORE,
    SAF_TREE,
    UNSAVED,
}

object DeletePolicy {
    /**
     * Android 11 (API 30) and newer support MediaStore `IS_TRASHED = 1` for app-owned
     * MediaStore files. Android 10 (API 29) has no MediaStore Trash API and must ask
     * for explicit confirmation before permanent deletion.
     */
    fun useMediaStoreTrash(sdkInt: Int): Boolean = sdkInt >= 30

    /**
     * Only MediaStore files on API 30+ can be moved to system Trash without permanent deletion.
     * Custom SAF folder files, internal unsaved files, and all files on API 29 require explicit
     * confirmation before permanent deletion.
     */
    fun canMoveToMediaStoreTrash(sdkInt: Int, source: ShotSource): Boolean =
        sdkInt >= 30 && source == ShotSource.MEDIA_STORE
}
