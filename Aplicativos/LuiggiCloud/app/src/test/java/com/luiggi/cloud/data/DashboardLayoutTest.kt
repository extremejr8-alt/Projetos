package com.luiggi.cloud.data

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class DashboardLayoutTest {
    @Test fun defaultLayoutIncludesEveryMetricAndSectionInStableOrder() {
        val layout = DashboardLayout()
        assertEquals(DashboardLayout.METRICS, layout.metricOrder)
        assertEquals(DashboardLayout.METRICS.toSet(), layout.visibleMetrics)
        assertEquals(DashboardLayout.SECTIONS, layout.sectionOrder)
        assertEquals(DashboardLayout.SECTIONS.toSet(), layout.visibleSections)
    }

    @Test fun reorderingAndHidingAreRepresentedWithoutDroppingOtherItems() {
        val layout = DashboardLayout().copy(
            metricOrder = listOf("cpu", "ram", "storage", "temperature", "battery", "wifi", "ip", "uptime"),
            visibleMetrics = DashboardLayout.METRICS.toSet() - "wifi",
            sectionOrder = listOf("services", "general", "metrics", "history", "connectivity", "device"),
        )
        assertEquals("cpu", layout.metricOrder.first())
        assertTrue("wifi" !in layout.visibleMetrics)
        assertEquals("services", layout.sectionOrder.first())
        assertEquals(8, layout.metricOrder.distinct().size)
    }
}
