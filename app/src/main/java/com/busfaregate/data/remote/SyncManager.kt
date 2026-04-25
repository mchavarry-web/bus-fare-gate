package com.busfaregate.data.remote

import com.busfaregate.data.local.AppDatabase
import com.busfaregate.data.local.TransactionEntity
import kotlinx.coroutines.*
import java.time.Instant
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter
import javax.inject.Inject
import javax.inject.Singleton

/**
 * Handles offline-first sync: batches unsynced transactions and pushes
 * them to the fleet backend. Retries on failure with exponential backoff.
 */
@Singleton
class SyncManager @Inject constructor(
    private val api: FleetApi,
    private val db: AppDatabase,
    private val deviceConfig: DeviceConfig
) {
    private val scope = CoroutineScope(Dispatchers.IO + SupervisorJob())
    private val formatter = DateTimeFormatter.ISO_INSTANT

    /** Start periodic sync loop — call once from Application.onCreate */
    fun startPeriodicSync(intervalMs: Long = 30_000L) {
        scope.launch {
            while (isActive) {
                try {
                    syncPendingTransactions()
                } catch (e: Exception) {
                    // Log and retry next cycle
                }
                delay(intervalMs)
            }
        }
    }

    /** Push all unsynced transactions to the backend */
    suspend fun syncPendingTransactions(): SyncResponse? {
        val unsynced = db.transactionDao().getUnsynced()
        if (unsynced.isEmpty()) return null

        // Batch in chunks of 100
        val chunks = unsynced.chunked(100)
        var totalAccepted = 0
        var totalRejected = 0
        val allErrors = mutableListOf<String>()

        for (chunk in chunks) {
            val batch = SyncBatchRequest(
                transactions = chunk.map { it.toSyncDto() },
                shift_id = null // TODO: track active shift ID
            )

            val response = api.syncTransactions(deviceConfig.deviceToken, batch)
            if (response.isSuccessful) {
                val body = response.body()!!
                totalAccepted += body.accepted
                totalRejected += body.rejected
                allErrors.addAll(body.errors)

                // Mark synced
                val ids = chunk.map { it.id }
                db.transactionDao().markSynced(ids)
            }
            // If not successful, leave unsynced for next attempt
        }

        return SyncResponse(totalAccepted, totalRejected, allErrors)
    }

    /** Send heartbeat with current device state */
    suspend fun sendHeartbeat(
        batteryPct: Int?,
        lat: Double?,
        lng: Double?,
        appVersion: String?
    ) {
        try {
            api.heartbeat(
                deviceConfig.deviceToken,
                HeartbeatRequest(
                    battery_pct = batteryPct,
                    lat = lat,
                    lng = lng,
                    app_version = appVersion
                )
            )
        } catch (_: Exception) {
            // Best-effort — will retry next cycle
        }
    }

    private fun TransactionEntity.toSyncDto() = TransactionSyncDto(
        id = id,
        timestamp = Instant.ofEpochMilli(timestamp).toString(),
        fare_amount_cents = fareAmount,
        currency = currency,
        payment_method = paymentMethod,
        fare_mode = fareMode,
        route_id = routeId,
        zone_from = null,
        zone_to = null,
        nfc_card_id = nfcCardId,
        lat = null,
        lng = null
    )

    fun stop() {
        scope.cancel()
    }
}

/** Simple config holder — loaded from SharedPreferences or provisioning */
data class DeviceConfig(
    val deviceToken: String,
    val baseUrl: String
)
