package com.busfaregate.device.relay

import android.content.Context
import android.hardware.usb.UsbManager
import com.felhr.usbserial.UsbSerialDevice
import com.felhr.usbserial.UsbSerialInterface
import dagger.hilt.android.qualifiers.ApplicationContext
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext
import javax.inject.Inject
import javax.inject.Singleton

/** Interface for gate relay control — real USB or simulated. */
interface IRelayController {
    fun connect(): Boolean
    suspend fun unlockTemporarily(durationMs: Long = 3000L)
    fun disconnect()
    fun isConnected(): Boolean
}

/**
 * Controls the solenoid lock via USB relay module (LCUS-1 / SH-UR01).
 * Protocol: serial commands at 9600 baud.
 */
@Singleton
class RelayController @Inject constructor(
    @ApplicationContext private val context: Context
) : IRelayController {
    private var serialPort: UsbSerialDevice? = null
    private var connected = false

    companion object {
        private val CMD_UNLOCK = byteArrayOf(0xA0.toByte(), 0x01, 0x01, 0xA2.toByte())
        private val CMD_LOCK = byteArrayOf(0xA0.toByte(), 0x01, 0x00, 0xA1.toByte())
        private const val BAUD_RATE = 9600
        private const val UNLOCK_DURATION_MS = 3000L
    }

    override fun connect(): Boolean {
        val usbManager = context.getSystemService(Context.USB_SERVICE) as UsbManager
        for (device in usbManager.deviceList.values) {
            val connection = usbManager.openDevice(device) ?: continue
            val port = UsbSerialDevice.createUsbSerialDevice(device, connection) ?: continue
            if (port.open()) {
                port.setBaudRate(BAUD_RATE)
                port.setDataBits(UsbSerialInterface.DATA_BITS_8)
                port.setStopBits(UsbSerialInterface.STOP_BITS_1)
                port.setParity(UsbSerialInterface.PARITY_NONE)
                port.setFlowControl(UsbSerialInterface.FLOW_CONTROL_OFF)
                serialPort = port
                connected = true
                lock()
                return true
            }
        }
        return false
    }

    override suspend fun unlockTemporarily(durationMs: Long) {
        withContext(Dispatchers.IO) {
            unlock()
            delay(durationMs)
            lock()
        }
    }

    private fun unlock() { serialPort?.write(CMD_UNLOCK) }
    private fun lock() { serialPort?.write(CMD_LOCK) }

    override fun disconnect() {
        lock()
        serialPort?.close()
        serialPort = null
        connected = false
    }

    override fun isConnected(): Boolean = connected
}
