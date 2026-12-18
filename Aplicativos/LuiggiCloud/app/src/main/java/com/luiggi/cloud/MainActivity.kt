package com.luiggi.cloud

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import com.luiggi.cloud.ui.dashboard.DashboardScreen
import com.luiggi.cloud.ui.theme.LuiggiCloudTheme

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            LuiggiCloudTheme {
                DashboardScreen()
            }
        }
    }
}
