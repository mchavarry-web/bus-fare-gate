package com.busfaregate.device.nfc

import android.app.Activity
import android.nfc.NfcAdapter
import android.nfc.Tag
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.SharedFlow
import javax.inject.Inject
import javax.inject.Singleton

/** Interface for NFC reading — real hardware or simulated. */
interface INfcReader {
    val cardTaps: SharedFlow<NfcCardEvent>
    fun enableForegroundDispatch(activity: Activity)
    fun disableForegroundDispatch(activity: Activity)
    fun handleIntent(intent: android.content.Intent)
    fun isNfcAvailable(activity: Activity): Boolean
    fun isNfcEnabled(activity: Activity): Boolean
}

data class NfcCardEvent(
    val cardId: String,
    val timestamp: Long = System.currentTimeMillis()
)

/**
 * Real NFC reader using Android NFC APIs.
 */
@Singleton
class NfcReader @Inject constructor() : INfcReader {

    private val _cardTaps = MutableSharedFlow<NfcCardEvent>(extraBufferCapacity = 1)
    override val cardTaps: SharedFlow<NfcCardEvent> = _cardTaps

    override fun enableForegroundDispatch(activity: Activity) {
        val adapter = NfcAdapter.getDefaultAdapter(activity) ?: return
        val intent = android.content.Intent(activity, activity::class.java).apply {
            addFlags(android.content.Intent.FLAG_ACTIVITY_SINGLE_TOP)
        }
        val pendingIntent = android.app.PendingIntent.getActivity(
            activity, 0, intent,
            android.app.PendingIntent.FLAG_UPDATE_CURRENT or android.app.PendingIntent.FLAG_MUTABLE
        )
        adapter.enableForegroundDispatch(activity, pendingIntent, null, null)
    }

    override fun disableForegroundDispatch(activity: Activity) {
        NfcAdapter.getDefaultAdapter(activity)?.disableForegroundDispatch(activity)
    }

    override fun handleIntent(intent: android.content.Intent) {
        val tag = intent.getParcelableExtra<Tag>(NfcAdapter.EXTRA_TAG) ?: return
        val cardId = tag.id.joinToString("") { "%02X".format(it) }
        _cardTaps.tryEmit(NfcCardEvent(cardId = cardId))
    }

    override fun isNfcAvailable(activity: Activity): Boolean {
        return NfcAdapter.getDefaultAdapter(activity) != null
    }

    override fun isNfcEnabled(activity: Activity): Boolean {
        return NfcAdapter.getDefaultAdapter(activity)?.isEnabled == true
    }
}
