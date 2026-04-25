package com.busfaregate.device.cash

import android.content.Context
import android.hardware.usb.UsbManager
import com.felhr.usbserial.UsbSerialDevice
import com.felhr.usbserial.UsbSerialInterface
import dagger.hilt.android.qualifiers.ApplicationContext
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.SharedFlow
import javax.inject.Inject
import javax.inject.Singleton

/** Interface for cash acceptor — real USB or simulated. */
interface ICashAcceptor {
    val cashInserted: SharedFlow<CashEvent>
    fun connect(): Boolean
    fun enable()
    fun disable()
    fun disconnect()
    fun isConnected(): Boolean
}

data class CashEvent(
    val amountCents: Int,
    val isCoin: Boolean,
    val timestamp: Long = System.currentTimeMillis()
)

/**
 * Real cash acceptor driver via USB serial.
 */
@Singleton
class CashAcceptor @Inject constructor(
    @ApplicationContext private val context: Context
) : ICashAcceptor {
    private var serialPort: UsbSerialDevice? = null
    private var connected = false

    private val _cashInserted = MutableSharedFlow<CashEvent>(extraBufferCapacity = 10)
    override val cashInserted: SharedFlow<CashEvent> = _cashInserted

    private val coinChannels = mapOf(
        0x01 to 10, 0x02 to 20, 0x03 to 50,
        0x04 to 100, 0x05 to 200, 0x06 to 500
    )
    private val billChannels = mapOf(
        0x10 to 1000, 0x11 to 2000, 0x12 to 5000, 0x13 to 10000
    )

    override fun connect(): Boolean {
        val usbManager = context.getSystemService(Context.USB_SERVICE) as UsbManager
        for (device in usbManager.deviceList.values) {
            val connection = usbManager.openDevice(device) ?: continue
            val port = UsbSerialDevice.createUsbSerialDevice(device, connection) ?: continue
            if (port.open()) {
                port.setBaudRate(9600)
                port.setDataBits(UsbSerialInterface.DATA_BITS_8)
                port.setStopBits(UsbSerialInterface.STOP_BITS_1)
                port.setParity(UsbSerialInterface.PARITY_NONE)
                port.read { data -> data?.let { parseAcceptorData(it) } }
                serialPort = port
                connected = true
                return true
            }
        }
        return false
    }

    private fun parseAcceptorData(data: ByteArray) {
        for (byte in data) {
            val code = byte.toInt() and 0xFF
            coinChannels[code]?.let { amount ->
                _cashInserted.tryEmit(CashEvent(amountCents = amount, isCoin = true))
                return
            }
            billChannels[code]?.let { amount ->
                _cashInserted.tryEmit(CashEvent(amountCents = amount, isCoin = false))
                return
            }
        }
    }

    override fun enable() { serialPort?.write(byteArrayOf(0x3E, 0x01)) }
    override fun disable() { serialPort?.write(byteArrayOf(0x3E, 0x00)) }

    override fun disconnect() {
        disable()
        serialPort?.close()
        serialPort = null
        connected = false
    }

    override fun isConnected(): Boolean = connected
}
