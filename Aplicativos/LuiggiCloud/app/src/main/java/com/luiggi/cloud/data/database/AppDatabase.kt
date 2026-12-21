package com.luiggi.cloud.data.database

import android.content.Context
import androidx.room.Database
import androidx.room.Room
import androidx.room.RoomDatabase
import androidx.room.migration.Migration
import androidx.sqlite.db.SupportSQLiteDatabase

@Database(
    entities = [MetricSnapshotEntity::class, ServiceCheckEntity::class, AlertEventEntity::class],
    version = 2,
    exportSchema = true,
)
abstract class AppDatabase : RoomDatabase() {
    abstract fun monitoringDao(): MonitoringDao

    companion object {
        @Volatile
        private var instance: AppDatabase? = null

        fun get(context: Context): AppDatabase = instance ?: synchronized(this) {
            instance ?: Room.databaseBuilder(
                context.applicationContext,
                AppDatabase::class.java,
                "luiggi_cloud.db",
            ).addMigrations(MIGRATION_1_2).build().also { instance = it }
        }

        private val MIGRATION_1_2 = object : Migration(1, 2) {
            override fun migrate(database: SupportSQLiteDatabase) {
                database.execSQL("ALTER TABLE metric_snapshots ADD COLUMN sourceDeviceId TEXT NOT NULL DEFAULT 'client'")
                database.execSQL("ALTER TABLE metric_snapshots ADD COLUMN deviceName TEXT")
                database.execSQL("ALTER TABLE metric_snapshots ADD COLUMN agentVersion TEXT")
                database.execSQL("ALTER TABLE metric_snapshots ADD COLUMN uptimeAvailable INTEGER NOT NULL DEFAULT 1")
                database.execSQL("CREATE INDEX IF NOT EXISTS index_metric_snapshots_sourceDeviceId_capturedAt ON metric_snapshots(sourceDeviceId, capturedAt)")
                database.execSQL("ALTER TABLE service_checks ADD COLUMN sourceDeviceId TEXT NOT NULL DEFAULT 'client'")
                database.execSQL("CREATE INDEX IF NOT EXISTS index_service_checks_sourceDeviceId_serviceKey_checkedAt ON service_checks(sourceDeviceId, serviceKey, checkedAt)")
            }
        }
    }
}
