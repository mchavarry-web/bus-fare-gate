package com.busfaregate.device.printer

import android.util.Log
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter

/**
 * Fake printer for emulator — logs the ticket to Logcat.
 */
class FakePrinter : ITicketPrinter {
    private val TAG = "FakePrinter"
    private val dateFormatter = DateTimeFormatter.ofPattern("dd/MM/yyyy HH:mm:ss")

    override fun connect(): Boolean {
        Log.d(TAG, "🖨️ Printer connected (simulated)")
        return true
    }

    override suspend fun printTicket(
        transactionId: String,
        fareAmount: Int,
        currency: String,
        paymentMethod: String,
        routeName: String?,
        passengerNumber: Int
    ) {
        val now = Instant.now().atZone(ZoneId.systemDefault()).format(dateFormatter)
        val amountStr = "%.2f".format(fareAmount / 100.0)
        Log.d(TAG, """
            |🖨️ ================================
            |    BOLETO DE VIAJE (SIMULATED)
            |================================
            | Fecha: $now
            | Ticket: ${transactionId.take(8).uppercase()}
            | Ruta: ${routeName ?: "N/A"}
            | Pasajero #$passengerNumber
            | Tarifa: $currency $amountStr
            | Pago: $paymentMethod
            |================================
        """.trimMargin())
    }

    override fun disconnect() {
        Log.d(TAG, "Printer disconnected")
    }

    override fun isConnected(): Boolean = true
}
