package com.busfaregate.device.relay

import android.util.Log
import kotlinx.coroutines.delay

/**
 * Fake relay for emulator testing — logs to Logcat instead of USB serial.
 */
class FakeRelayController : IRelayController {
    private val TAG = "FakeRelay"
    private var connected = true

    override fun connect(): Boolean {
        Log.d(TAG, "🔌 Relay connected (simulated)")
        connected = true
        return true
    }

    override suspend fun unlockTemporarily(durationMs: Long) {
        Log.d(TAG, "🔓 Gate UNLOCKED")
        delay(durationMs)
        Log.d(TAG, "🔒 Gate LOCKED")
    }

    override fun disconnect() {
        Log.d(TAG, "Relay disconnected")
        connected = false
    }

    override fun isConnected(): Boolean = connected
}
