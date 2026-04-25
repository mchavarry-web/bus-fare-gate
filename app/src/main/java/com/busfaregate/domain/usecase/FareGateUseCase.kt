package com.busfaregate.domain.usecase

import com.busfaregate.data.repository.TransactionRepository
import com.busfaregate.device.cash.ICashAcceptor
import com.busfaregate.device.nfc.INfcReader
import com.busfaregate.device.printer.ITicketPrinter
import com.busfaregate.device.relay.IRelayController
import com.busfaregate.domain.model.*
import kotlinx.coroutines.flow.*
import javax.inject.Inject
import javax.inject.Singleton

/**
 * Orchestrates the full fare gate flow:
 * Payment received → Record transaction → Print ticket → Unlock gate
 */
@Singleton
class FareGateUseCase @Inject constructor(
    private val relay: IRelayController,
    private val printer: ITicketPrinter,
    private val nfcReader: INfcReader,
    private val cashAcceptor: ICashAcceptor,
    private val repository: TransactionRepository
) {
    private val _gateState = MutableStateFlow(GateState.LOCKED)
    val gateState: StateFlow<GateState> = _gateState.asStateFlow()

    private val _passengerCount = MutableStateFlow(PassengerCount())
    val passengerCount: StateFlow<PassengerCount> = _passengerCount.asStateFlow()

    private val _error = MutableSharedFlow<String>(extraBufferCapacity = 1)
    val error: SharedFlow<String> = _error

    private var fareConfig = FareConfig()
    private var currentCashInserted = 0
    private var routeName: String? = null

    fun updateFareConfig(config: FareConfig) {
        fareConfig = config
    }

    fun setRouteName(name: String) {
        routeName = name
    }

    /** Start listening for NFC taps */
    fun observeNfcPayments(): Flow<Unit> = nfcReader.cardTaps.map { event ->
        processPayment(
            amount = fareConfig.flatRate,
            method = PaymentMethod.NFC_CARD,
            nfcCardId = event.cardId
        )
    }

    /** Start listening for cash insertions */
    fun observeCashPayments(): Flow<Unit> = cashAcceptor.cashInserted.map { event ->
        currentCashInserted += event.amountCents
        val requiredFare = fareConfig.flatRate

        if (currentCashInserted >= requiredFare) {
            val method = if (event.isCoin) PaymentMethod.CASH_COIN else PaymentMethod.CASH_BILL
            processPayment(amount = requiredFare, method = method)
            currentCashInserted = 0
        }
    }

    /** Process a completed payment */
    private suspend fun processPayment(
        amount: Int,
        method: PaymentMethod,
        nfcCardId: String? = null
    ) {
        try {
            _gateState.value = GateState.PROCESSING

            val transaction = Transaction(
                fareAmount = amount,
                currency = fareConfig.currency,
                paymentMethod = method,
                fareMode = fareConfig.mode,
                routeId = routeName,
                nfcCardId = nfcCardId
            )
            repository.saveTransaction(transaction)

            val current = _passengerCount.value
            _passengerCount.value = current.copy(
                total = current.total + 1,
                cashPayments = current.cashPayments + if (method == PaymentMethod.CASH_COIN || method == PaymentMethod.CASH_BILL) 1 else 0,
                digitalPayments = current.digitalPayments + if (method == PaymentMethod.NFC_CARD || method == PaymentMethod.QR_CODE) 1 else 0,
                totalRevenue = current.totalRevenue + amount
            )

            _gateState.value = GateState.PRINTING
            printer.printTicket(
                transactionId = transaction.id,
                fareAmount = amount,
                currency = fareConfig.currency,
                paymentMethod = method.name.replace("_", " "),
                routeName = routeName,
                passengerNumber = _passengerCount.value.total
            )

            _gateState.value = GateState.UNLOCKED
            relay.unlockTemporarily()

            _gateState.value = GateState.LOCKED

        } catch (e: Exception) {
            _gateState.value = GateState.ERROR
            _error.tryEmit("Error: ${e.message}")
            _gateState.value = GateState.LOCKED
        }
    }

    /** Manual payment trigger (for driver override or testing) */
    suspend fun manualEntry(amount: Int, method: PaymentMethod = PaymentMethod.CASH_COIN) {
        processPayment(amount, method)
    }

    fun resetShift() {
        _passengerCount.value = PassengerCount()
        currentCashInserted = 0
    }

    fun getCurrentCashInserted(): Int = currentCashInserted
}
