package com.busfaregate.device.cash

import android.util.Log
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.SharedFlow

/**
 * Fake cash acceptor for emulator testing.
 * Exposes a method to simulate coin/bill insertion from the UI.
 */
class FakeCashAcceptor : ICashAcceptor {
    private val TAG = "FakeCash"

    private val _cashInserted = MutableSharedFlow<CashEvent>(extraBufferCapacity = 10)
    override val cashInserted: SharedFlow<CashEvent> = _cashInserted

    override fun connect(): Boolean {
        Log.d(TAG, "🪙 Cash acceptor connected (simulated)")
        return true
    }

    /** Call from test UI to simulate inserting a coin or bill */
    fun simulateInsert(amountCents: Int, isCoin: Boolean = true) {
        Log.d(TAG, "💰 Simulated ${if (isCoin) "coin" else "bill"}: ${amountCents / 100.0} PEN")
        _cashInserted.tryEmit(CashEvent(amountCents = amountCents, isCoin = isCoin))
    }

    override fun enable() { Log.d(TAG, "Cash acceptor enabled") }
    override fun disable() { Log.d(TAG, "Cash acceptor disabled") }
    override fun disconnect() { Log.d(TAG, "Cash acceptor disconnected") }
    override fun isConnected(): Boolean = true
}
