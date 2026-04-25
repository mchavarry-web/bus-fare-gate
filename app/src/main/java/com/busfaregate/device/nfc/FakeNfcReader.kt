package com.busfaregate.device.nfc

import android.app.Activity
import android.util.Log
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.SharedFlow

/**
 * Fake NFC reader for emulator testing.
 * Exposes a method to simulate card taps from the UI.
 */
class FakeNfcReader : INfcReader {
    private val TAG = "FakeNfc"

    private val _cardTaps = MutableSharedFlow<NfcCardEvent>(extraBufferCapacity = 1)
    override val cardTaps: SharedFlow<NfcCardEvent> = _cardTaps

    /** Call from test UI to simulate an NFC card tap */
    fun simulateTap(cardId: String = "FAKE%04X".format((1000..9999).random())) {
        Log.d(TAG, "💳 Simulated NFC tap: $cardId")
        _cardTaps.tryEmit(NfcCardEvent(cardId = cardId))
    }

    override fun enableForegroundDispatch(activity: Activity) {}
    override fun disableForegroundDispatch(activity: Activity) {}
    override fun handleIntent(intent: android.content.Intent) {}
    override fun isNfcAvailable(activity: Activity): Boolean = true
    override fun isNfcEnabled(activity: Activity): Boolean = true
}
