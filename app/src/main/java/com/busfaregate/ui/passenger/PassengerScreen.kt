package com.busfaregate.ui.passenger

import androidx.compose.animation.*
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.hilt.navigation.compose.hiltViewModel
import com.busfaregate.domain.model.GateState

@Composable
fun PassengerScreen(
    viewModel: PassengerViewModel = hiltViewModel()
) {
    val gateState by viewModel.gateState.collectAsState()
    val passengerCount by viewModel.passengerCount.collectAsState()
    val cashInserted by viewModel.cashInserted.collectAsState()
    val fareConfig by viewModel.fareConfig.collectAsState()

    val fareDisplay = "%.2f".format(fareConfig.flatRate / 100.0)
    val cashDisplay = "%.2f".format(cashInserted / 100.0)

    Row(
        modifier = Modifier
            .fillMaxSize()
            .background(Color(0xFF1A1A2E))
            .padding(24.dp),
        horizontalArrangement = Arrangement.spacedBy(24.dp)
    ) {
        // Left panel: Gate status + instructions
        Column(
            modifier = Modifier
                .weight(1f)
                .fillMaxHeight(),
            verticalArrangement = Arrangement.Center,
            horizontalAlignment = Alignment.CenterHorizontally
        ) {
            GateStatusIndicator(gateState)

            Spacer(modifier = Modifier.height(32.dp))

            // Fare display
            Text(
                text = "TARIFA",
                color = Color.White.copy(alpha = 0.7f),
                fontSize = 18.sp,
                letterSpacing = 4.sp
            )
            Text(
                text = "${fareConfig.currency} $fareDisplay",
                color = Color.White,
                fontSize = 48.sp,
                fontWeight = FontWeight.Bold
            )

            // Show cash running total if inserting
            if (cashInserted > 0 && gateState == GateState.LOCKED) {
                Spacer(modifier = Modifier.height(16.dp))
                Text(
                    text = "Insertado: ${fareConfig.currency} $cashDisplay",
                    color = Color(0xFF4CAF50),
                    fontSize = 24.sp,
                    fontWeight = FontWeight.Medium
                )
                LinearProgressIndicator(
                    progress = { (cashInserted.toFloat() / fareConfig.flatRate).coerceIn(0f, 1f) },
                    modifier = Modifier
                        .fillMaxWidth(0.6f)
                        .padding(top = 8.dp)
                        .height(8.dp),
                    color = Color(0xFF4CAF50),
                    trackColor = Color.White.copy(alpha = 0.2f)
                )
            }
        }

        // Right panel: Payment instructions + stats
        Column(
            modifier = Modifier
                .weight(1f)
                .fillMaxHeight(),
            verticalArrangement = Arrangement.SpaceBetween,
            horizontalAlignment = Alignment.CenterHorizontally
        ) {
            // Payment instructions
            Card(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(16.dp),
                colors = CardDefaults.cardColors(containerColor = Color(0xFF16213E))
            ) {
                Column(
                    modifier = Modifier.padding(24.dp),
                    horizontalAlignment = Alignment.CenterHorizontally
                ) {
                    Text(
                        text = "FORMAS DE PAGO",
                        color = Color.White,
                        fontSize = 20.sp,
                        fontWeight = FontWeight.Bold,
                        letterSpacing = 2.sp
                    )
                    Spacer(modifier = Modifier.height(16.dp))

                    PaymentOption(emoji = "💳", label = "Acerque su tarjeta NFC")
                    PaymentOption(emoji = "🪙", label = "Inserte monedas")
                    PaymentOption(emoji = "💵", label = "Inserte billetes")
                }
            }

            // Passenger counter
            Card(
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(16.dp),
                colors = CardDefaults.cardColors(containerColor = Color(0xFF0F3460))
            ) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(20.dp),
                    horizontalArrangement = Arrangement.SpaceEvenly
                ) {
                    StatItem("Pasajeros", "${passengerCount.total}")
                    StatItem("Efectivo", "${passengerCount.cashPayments}")
                    StatItem("Digital", "${passengerCount.digitalPayments}")
                    StatItem(
                        "Recaudado",
                        "${fareConfig.currency} ${"%.2f".format(passengerCount.totalRevenue / 100.0)}"
                    )
                }
            }

            // Test button (remove in production)
            Button(
                onClick = { viewModel.simulatePayment() },
                colors = ButtonDefaults.buttonColors(containerColor = Color(0xFFE94560)),
                shape = RoundedCornerShape(12.dp),
                modifier = Modifier.fillMaxWidth()
            ) {
                Text("⚡ SIMULAR PAGO (TEST)", fontSize = 16.sp)
            }
        }
    }
}

@Composable
private fun GateStatusIndicator(state: GateState) {
    val (color, text, emoji) = when (state) {
        GateState.LOCKED -> Triple(Color(0xFFE94560), "PAGUE PARA INGRESAR", "🔒")
        GateState.AWAITING_PAYMENT -> Triple(Color(0xFFFFC107), "ESPERANDO PAGO...", "⏳")
        GateState.PROCESSING -> Triple(Color(0xFF2196F3), "PROCESANDO...", "⚙️")
        GateState.PRINTING -> Triple(Color(0xFF9C27B0), "IMPRIMIENDO BOLETO...", "🖨️")
        GateState.UNLOCKED -> Triple(Color(0xFF4CAF50), "¡ADELANTE!", "✅")
        GateState.ERROR -> Triple(Color(0xFFF44336), "ERROR - INTENTE DE NUEVO", "❌")
    }

    Text(text = emoji, fontSize = 72.sp)
    Spacer(modifier = Modifier.height(8.dp))
    Text(
        text = text,
        color = color,
        fontSize = 28.sp,
        fontWeight = FontWeight.Bold,
        textAlign = TextAlign.Center
    )
}

@Composable
private fun PaymentOption(emoji: String, label: String) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Text(text = emoji, fontSize = 32.sp)
        Spacer(modifier = Modifier.width(16.dp))
        Text(text = label, color = Color.White, fontSize = 18.sp)
    }
}

@Composable
private fun StatItem(label: String, value: String) {
    Column(horizontalAlignment = Alignment.CenterHorizontally) {
        Text(
            text = value,
            color = Color.White,
            fontSize = 24.sp,
            fontWeight = FontWeight.Bold
        )
        Text(
            text = label,
            color = Color.White.copy(alpha = 0.7f),
            fontSize = 12.sp
        )
    }
}
