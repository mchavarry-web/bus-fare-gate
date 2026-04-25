package com.busfaregate.data.remote

import com.busfaregate.data.local.TransactionEntity
import retrofit2.Response
import retrofit2.http.*

/** DTOs matching the backend API schemas */

data class SyncBatchRequest(
    val transactions: List<TransactionSyncDto>,
    val shift_id: String? = null
)

data class TransactionSyncDto(
    val id: String,
    val timestamp: String,  // ISO-8601
    val fare_amount_cents: Int,
    val currency: String,
    val payment_method: String,
    val fare_mode: String,
    val route_id: String?,
    val zone_from: String?,
    val zone_to: String?,
    val nfc_card_id: String?,
    val lat: Double?,
    val lng: Double?
)

data class SyncResponse(
    val accepted: Int,
    val rejected: Int,
    val errors: List<String>
)

data class HeartbeatRequest(
    val battery_pct: Int?,
    val lat: Double?,
    val lng: Double?,
    val app_version: String?,
    val extra: Map<String, Any>? = null
)

data class TelemetryPointDto(
    val timestamp: String,
    val lat: Double,
    val lng: Double,
    val speed_kmh: Double?,
    val heading_deg: Double?,
    val odometer_km: Double?
)

data class TelemetryBatchRequest(
    val shift_id: String,
    val points: List<TelemetryPointDto>
)

/** Retrofit API interface for the fleet backend */
interface FleetApi {

    @POST("api/v1/device/sync")
    suspend fun syncTransactions(
        @Header("X-Device-Token") token: String,
        @Body batch: SyncBatchRequest
    ): Response<SyncResponse>

    @POST("api/v1/device/heartbeat")
    suspend fun heartbeat(
        @Header("X-Device-Token") token: String,
        @Body body: HeartbeatRequest
    ): Response<Unit>

    @POST("api/v1/device/telemetry")
    suspend fun uploadTelemetry(
        @Header("X-Device-Token") token: String,
        @Body batch: TelemetryBatchRequest
    ): Response<Unit>
}
