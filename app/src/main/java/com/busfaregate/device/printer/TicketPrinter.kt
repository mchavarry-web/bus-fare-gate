package com.busfaregate.device.printer

import android.content.Context
import android.hardware.usb.UsbManager
import com.felhr.usbserial.UsbSerialDevice
import com.felhr.usbserial.UsbSerialInterface
import dagger.hilt.android.qualifiers.ApplicationContext
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import javax.inject.Inject
import javax.inject.Singleton

/** Interface for ticket printing — real ESC/POS or simulated. */
interface ITicketPrinter {
    fun connect(): Boolean
    suspend fun printTicket(
        transactionId: String,
        fareAmount: Int,
        currency: String,
        paymentMethod: String,
        routeName: String?,
        passengerNumber: Int
    )
    fun disconnect()
    fun isConnected(): Boolean
}

/**
 * ESC/POS thermal receipt printer driver over USB serial.
 */
@Singleton
class TicketPrinter @Inject constructor(
    @ApplicationContext private val context: Context
) : ITicketPrinter {
    private var serialPort: UsbSerialDevice? = null
    private var connected = false

    companion object {
        private const val BAUD_RATE = 9600
        private val INIT = byteArrayOf(0x1B, 0x40)
        private val CENTER = byteArrayOf(0x1B, 0x61, 0x01)
        private val LEFT = byteArrayOf(0x1B, 0x61, 0x00)
        private val BOLD_ON = byteArrayOf(0x1B, 0x45, 0x01)
        private val BOLD_OFF = byteArrayOf(0x1B, 0x45, 0x00)
        private val DOUBLE_HEIGHT = byteArrayOf(0x1D, 0x21, 0x01)
        private val NORMAL_SIZE = byteArrayOf(0x1D, 0x21, 0x00)
        private val CUT = byteArrayOf(0x1D, 0x56, 0x00)
        private val FEED = byteArrayOf(0x1B, 0x64, 0x04)
        private val dateFormatter = DateTimeFormatter.ofPattern("dd/MM/yyyy HH:mm:ss")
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
                serialPort = port
                connected = true
                write(INIT)
                return true
            }
        }
        return false
    }

    override suspend fun printTicket(
        transactionId: String,
        fareAmount: Int,
        currency: String,
        paymentMethod: String,
        routeName: String?,
        passengerNumber: Int
    ) = withContext(Dispatchers.IO) {
        val now = Instant.now().atZone(ZoneId.systemDefault()).format(dateFormatter)
        val amountStr = "%.2f".format(fareAmount / 100.0)

        write(INIT)
        write(CENTER); write(BOLD_ON); write(DOUBLE_HEIGHT)
        printLine("BOLETO DE VIAJE")
        write(NORMAL_SIZE); write(BOLD_OFF)
        printLine("================================")
        write(LEFT)
        printLine("Fecha: $now")
        printLine("Ticket: ${transactionId.take(8).uppercase()}")
        routeName?.let { printLine("Ruta: $it") }
        printLine("Pasajero #$passengerNumber")
        printLine("--------------------------------")
        write(BOLD_ON)
        printLine("Tarifa: $currency $amountStr")
        write(BOLD_OFF)
        printLine("Pago: $paymentMethod")
        printLine("================================")
        write(CENTER)
        printLine("Gracias por su viaje!")
        printLine("")
        write(FEED); write(CUT)
    }

    private fun write(data: ByteArray) { serialPort?.write(data) }
    private fun printLine(text: String) { serialPort?.write("$text\n".toByteArray(Charsets.ISO_8859_1)) }

    override fun disconnect() {
        serialPort?.close()
        serialPort = null
        connected = false
    }

    override fun isConnected(): Boolean = connected
}
