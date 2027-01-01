package org.pandashot.android.core

import android.content.Context
import androidx.annotation.StringRes
import androidx.compose.runtime.Composable
import androidx.compose.ui.res.stringResource

sealed interface UiMessage {
    data class Res(
        @StringRes val resId: Int,
        val args: List<Any> = emptyList(),
    ) : UiMessage

    data class Plain(val text: String) : UiMessage
}

fun UiMessage.resolve(context: Context): String = when (this) {
    is UiMessage.Res -> if (args.isEmpty()) {
        context.getString(resId)
    } else {
        context.getString(resId, *args.toTypedArray())
    }
    is UiMessage.Plain -> text
}

@Composable
fun UiMessage.asString(): String = when (this) {
    is UiMessage.Res -> if (args.isEmpty()) {
        stringResource(resId)
    } else {
        stringResource(resId, *args.toTypedArray())
    }
    is UiMessage.Plain -> text
}
