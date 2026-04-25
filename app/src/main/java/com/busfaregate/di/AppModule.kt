package com.busfaregate.di

import android.content.Context
import android.os.Build
import androidx.room.Room
import com.busfaregate.data.local.AppDatabase
import com.busfaregate.device.cash.CashAcceptor
import com.busfaregate.device.cash.FakeCashAcceptor
import com.busfaregate.device.cash.ICashAcceptor
import com.busfaregate.device.nfc.FakeNfcReader
import com.busfaregate.device.nfc.INfcReader
import com.busfaregate.device.nfc.NfcReader
import com.busfaregate.device.printer.FakePrinter
import com.busfaregate.device.printer.ITicketPrinter
import com.busfaregate.device.printer.TicketPrinter
import com.busfaregate.device.relay.FakeRelayController
import com.busfaregate.device.relay.IRelayController
import com.busfaregate.device.relay.RelayController
import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.android.qualifiers.ApplicationContext
import dagger.hilt.components.SingletonComponent
import javax.inject.Singleton

@Module
@InstallIn(SingletonComponent::class)
object AppModule {

    /** Detect if running on emulator */
    private fun isEmulator(): Boolean {
        return (Build.FINGERPRINT.startsWith("generic")
                || Build.FINGERPRINT.startsWith("unknown")
                || Build.MODEL.contains("google_sdk")
                || Build.MODEL.contains("Emulator")
                || Build.MODEL.contains("Android SDK built for x86")
                || Build.MANUFACTURER.contains("Genymotion")
                || Build.BRAND.startsWith("generic")
                || Build.DEVICE.startsWith("generic")
                || Build.PRODUCT.contains("sdk")
                || Build.PRODUCT.contains("emulator")
                || Build.HARDWARE.contains("goldfish")
                || Build.HARDWARE.contains("ranchu"))
    }

    @Provides
    @Singleton
    fun provideDatabase(@ApplicationContext context: Context): AppDatabase {
        return Room.databaseBuilder(
            context,
            AppDatabase::class.java,
            "busfaregate.db"
        ).build()
    }

    @Provides
    @Singleton
    fun provideRelayController(@ApplicationContext context: Context): IRelayController {
        return if (isEmulator()) FakeRelayController() else RelayController(context)
    }

    @Provides
    @Singleton
    fun provideTicketPrinter(@ApplicationContext context: Context): ITicketPrinter {
        return if (isEmulator()) FakePrinter() else TicketPrinter(context)
    }

    @Provides
    @Singleton
    fun provideCashAcceptor(@ApplicationContext context: Context): ICashAcceptor {
        return if (isEmulator()) FakeCashAcceptor() else CashAcceptor(context)
    }

    @Provides
    @Singleton
    fun provideNfcReader(): INfcReader {
        return if (isEmulator()) FakeNfcReader() else NfcReader()
    }
}
