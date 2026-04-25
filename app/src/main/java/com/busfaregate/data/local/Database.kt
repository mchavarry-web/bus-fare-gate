package com.busfaregate.data.local

import androidx.room.*
import kotlinx.coroutines.flow.Flow

@Entity(tableName = "transactions")
data class TransactionEntity(
    @PrimaryKey val id: String,
    val timestamp: Long,
    val fareAmount: Int,
    val currency: String,
    val paymentMethod: String,
    val fareMode: String,
    val routeId: String?,
    val nfcCardId: String?,
    val synced: Boolean = false
)

@Dao
interface TransactionDao {
    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insert(transaction: TransactionEntity)

    @Query("SELECT * FROM transactions WHERE synced = 0 ORDER BY timestamp ASC")
    suspend fun getUnsynced(): List<TransactionEntity>

    @Query("UPDATE transactions SET synced = 1 WHERE id IN (:ids)")
    suspend fun markSynced(ids: List<String>)

    @Query("SELECT COUNT(*) FROM transactions WHERE timestamp > :since")
    fun getCountSince(since: Long): Flow<Int>

    @Query("SELECT SUM(fareAmount) FROM transactions WHERE timestamp > :since")
    fun getRevenueSince(since: Long): Flow<Int?>
}

@Database(entities = [TransactionEntity::class], version = 1, exportSchema = false)
abstract class AppDatabase : RoomDatabase() {
    abstract fun transactionDao(): TransactionDao
}
