package com.busfaregate.domain.model

import java.time.Instant
import java.util.UUID

/** Fare calculation mode */
enum class FareMode {
    FLAT_RATE,
    ZONE_BASED,
    DISTANCE_BASED,
    MANUAL
}

/** Payment method used */
enum class PaymentMethod {
    NFC_CARD,
    CASH_COIN,
    CASH_BILL,
    QR_CODE
}

/** Represents a single passenger transaction */
data class Transaction(
    val id: String = UUID.randomUUID().toString(),
    val timestamp: Instant = Instant.now(),
    val fareAmount: Int,          // amount in smallest currency unit (cents)
    val currency: String = "PEN", // Peruvian Sol default
    val paymentMethod: PaymentMethod,
    val fareMode: FareMode,
    val routeId: String? = null,
    val zoneFrom: String? = null,
    val zoneTo: String? = null,
    val nfcCardId: String? = null,
    val synced: Boolean = false
)

/** Current gate state */
enum class GateState {
    LOCKED,          // Waiting for passenger
    AWAITING_PAYMENT,// Passenger detected, waiting for payment
    PROCESSING,      // Payment being processed
    PRINTING,        // Printing ticket
    UNLOCKED,        // Gate open, passenger entering
    ERROR            // Something went wrong
}

/** Passenger count for a trip/shift */
data class PassengerCount(
    val total: Int = 0,
    val cashPayments: Int = 0,
    val digitalPayments: Int = 0,
    val totalRevenue: Int = 0    // smallest currency unit
)

/** Fare configuration */
data class FareConfig(
    val mode: FareMode = FareMode.FLAT_RATE,
    val flatRate: Int = 150,     // 1.50 PEN default
    val zones: Map<String, Int> = emptyMap(),  // zone pair -> fare
    val currency: String = "PEN"
)
