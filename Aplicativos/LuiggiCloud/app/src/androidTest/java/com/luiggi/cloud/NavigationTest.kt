package com.luiggi.cloud

import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.performClick
import androidx.test.ext.junit.runners.AndroidJUnit4
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class NavigationTest {
    @get:Rule val compose = createAndroidComposeRule<MainActivity>()

    @Test fun opensAllFiveNavigationDestinations() {
        compose.onNodeWithText("Servidor pessoal").assertIsDisplayed()

        compose.onNodeWithTag("nav_SERVICES").performClick()
        compose.onNodeWithText("Serviços monitorados").assertIsDisplayed()

        compose.onNodeWithTag("nav_HISTORY").performClick()
        compose.onNodeWithText("Últimas 24 horas", substring = true).assertIsDisplayed()

        compose.onNodeWithTag("nav_ALERTS").performClick()
        compose.onNodeWithText("Limites de monitoramento").assertIsDisplayed()

        compose.onNodeWithTag("nav_SETTINGS").performClick()
        compose.onNodeWithText("Retenção do histórico", substring = true).assertIsDisplayed()

        compose.onNodeWithTag("nav_HOME").performClick()
        compose.onNodeWithText("RAM").assertIsDisplayed()
    }
}
