package com.busfaregate.data.repository

import com.busfaregate.data.local.AppDatabase
import com.busfaregate.data.local.TransactionEntity
import com.busfaregate.domain.model.Transaction
import javax.inject.Inject
import javax.inject.Singleton

@Singleton
class TransactionRepository @Inject constructor(
    private val db: AppDatabase
) {
    suspend fun saveTransaction(tx: Transaction) {
        db.transactionDao().insert(
            TransactionEntity(
                id = tx.id,
                timestamp = tx.timestamp.toEpochMilli(),
                fareAmount = tx.fareAmount,
                currency = tx.currency,
                paymentMethod = tx.paymentMethod.name,
                fareMode = tx.fareMode.name,
                routeId = tx.routeId,
                nfcCardId = tx.nfcCardId,
                synced = false
            )
        )
    }

    suspend fun getUnsyncedTransactions(): List<TransactionEntity> {
        return db.transactionDao().getUnsynced()
    }

    suspend fun markSynced(ids: List<String>) {
        db.transactionDao().markSynced(ids)
    }
}
