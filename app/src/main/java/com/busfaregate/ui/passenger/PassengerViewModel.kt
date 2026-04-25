package com.busfaregate.ui.passenger

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.busfaregate.domain.model.*
import com.busfaregate.domain.usecase.FareGateUseCase
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.*
import kotlinx.coroutines.launch
import javax.inject.Inject

@HiltViewModel
class PassengerViewModel @Inject constructor(
    private val fareGate: FareGateUseCase
) : ViewModel() {

    val gateState: StateFlow<GateState> = fareGate.gateState
    val passengerCount: StateFlow<PassengerCount> = fareGate.passengerCount

    private val _cashInserted = MutableStateFlow(0)
    val cashInserted: StateFlow<Int> = _cashInserted.asStateFlow()

    val errors: SharedFlow<String> = fareGate.error

    val fareConfig = MutableStateFlow(FareConfig())

    init {
        // Observe NFC payments
        viewModelScope.launch {
            fareGate.observeNfcPayments().collect()
        }

        // Observe cash payments and track running total
        viewModelScope.launch {
            fareGate.observeCashPayments().collect {
                _cashInserted.value = fareGate.getCurrentCashInserted()
            }
        }
    }

    fun updateFareConfig(config: FareConfig) {
        fareConfig.value = config
        fareGate.updateFareConfig(config)
    }

    /** For testing / driver override */
    fun simulatePayment() {
        viewModelScope.launch {
            fareGate.manualEntry(fareConfig.value.flatRate)
        }
    }
}
