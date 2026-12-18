package com.luiggi.cloud.services

import org.junit.Assert.assertEquals
import org.junit.Test
import java.net.ConnectException
import java.net.SocketTimeoutException
import java.net.UnknownHostException

class ServiceStatusTest {
    @Test fun distinguishesHealthyOfflineAndUnexpectedHttpResponses() {
        assertEquals(ServiceStatus.ONLINE, classifyHttpStatus(200))
        assertEquals(ServiceStatus.OFFLINE, classifyHttpStatus(503))
        assertEquals(ServiceStatus.DEGRADED, classifyHttpStatus(404))
    }

    @Test fun distinguishesRefusedConnectionFromConnectionErrors() {
        assertEquals(ServiceStatus.OFFLINE, classifyConnectionError(ConnectException("refused")))
        assertEquals(ServiceStatus.CONNECTION_ERROR, classifyConnectionError(UnknownHostException("dns")))
        assertEquals(ServiceStatus.CONNECTION_ERROR, classifyConnectionError(SocketTimeoutException("timeout")))
    }
}
