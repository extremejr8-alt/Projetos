"""
Testes para Readiness State Machine — Fase 3.3
"""

from __future__ import annotations

import time
import unittest

from aether_host.readiness import (
    ReadinessState,
    ComponentStatus,
    ComponentHealth,
    ReadinessContext,
    get_readiness_context,
    reset_readiness_context,
)


class TestReadinessStateEnum(unittest.TestCase):
    """Testes para enum ReadinessState."""

    def test_all_states_exist(self):
        """Verifica que todos os estados esperados existem."""
        expected = {
            "UNINITIALIZED", "INITIALIZING", "LOCAL_READY",
            "GUI_SESSION_READY", "CORE_CONNECTED", "DEGRADED",
            "STOPPING", "STOPPED", "CRITICAL_ERROR",
        }
        actual = {s.name for s in ReadinessState}
        self.assertEqual(actual, expected)

    def test_state_values(self):
        """Verifica valores dos estados."""
        self.assertEqual(ReadinessState.LOCAL_READY.value, "local_ready")
        self.assertEqual(ReadinessState.GUI_SESSION_READY.value, "gui_session_ready")
        self.assertEqual(ReadinessState.CORE_CONNECTED.value, "core_connected")


class TestComponentStatusEnum(unittest.TestCase):
    """Testes para enum ComponentStatus."""

    def test_all_statuses(self):
        expected = {"HEALTHY", "DEGRADED", "UNAVAILABLE", "ERROR"}
        actual = {s.name for s in ComponentStatus}
        self.assertEqual(actual, expected)


class TestComponentHealth(unittest.TestCase):
    """Testes para ComponentHealth."""

    def test_creation(self):
        """Criação básica de ComponentHealth."""
        ch = ComponentHealth(
            name="test_comp",
            status=ComponentStatus.HEALTHY,
            details="all good",
            last_check=123.456,
        )
        self.assertEqual(ch.name, "test_comp")
        self.assertEqual(ch.status, ComponentStatus.HEALTHY)
        self.assertEqual(ch.details, "all good")
        self.assertEqual(ch.last_check, 123.456)

    def test_to_dict(self):
        """Serialização para dict."""
        ch = ComponentHealth(
            name="test_comp",
            status=ComponentStatus.DEGRADED,
            details="degraded reason",
            last_check=123.456,
        )
        d = ch.to_dict()
        self.assertEqual(d["name"], "test_comp")
        self.assertEqual(d["status"], "degraded")
        self.assertEqual(d["details"], "degraded reason")
        self.assertEqual(d["last_check"], 123.456)


class TestReadinessContext(unittest.TestCase):
    """Testes para ReadinessContext."""

    def setUp(self):
        reset_readiness_context()
        self.ctx = ReadinessContext()

    def tearDown(self):
        reset_readiness_context()

    def test_initial_state(self):
        """Estado inicial é UNINITIALIZED."""
        self.assertEqual(self.ctx.state, ReadinessState.UNINITIALIZED)
        self.assertEqual(len(self.ctx.components), 0)
        self.assertEqual(self.ctx.transition_count, 0)
        self.assertEqual(self.ctx.error_count, 0)

    def test_valid_transition_uninitialized_to_initializing(self):
        """Transição válida UNINITIALIZED -> INITIALIZING."""
        result = self.ctx.transition(ReadinessState.INITIALIZING, "starting up")
        self.assertTrue(result)
        self.assertEqual(self.ctx.state, ReadinessState.INITIALIZING)
        self.assertEqual(self.ctx.transition_count, 1)
        self.assertIn("readiness_state", self.ctx.components)

    def test_valid_transition_chain(self):
        """Cadeia de transições válidas."""
        self.ctx.transition(ReadinessState.INITIALIZING, "init")
        self.ctx.transition(ReadinessState.LOCAL_READY, "local ready")
        self.ctx.transition(ReadinessState.GUI_SESSION_READY, "gui ready")
        self.ctx.transition(ReadinessState.CORE_CONNECTED, "core connected")

        self.assertEqual(self.ctx.state, ReadinessState.CORE_CONNECTED)
        self.assertEqual(self.ctx.transition_count, 4)

    def test_invalid_transition_rejected(self):
        """Transição inválida é rejeitada."""
        # UNINITIALIZED não pode ir direto para LOCAL_READY
        result = self.ctx.transition(ReadinessState.LOCAL_READY, "invalid")
        self.assertFalse(result)
        self.assertEqual(self.ctx.state, ReadinessState.UNINITIALIZED)
        self.assertEqual(self.ctx.transition_count, 0)

    def test_transition_to_same_state_rejected(self):
        """Transição para mesmo estado é rejeitada (não está na lista válida)."""
        self.ctx.transition(ReadinessState.INITIALIZING, "init")
        result = self.ctx.transition(ReadinessState.INITIALIZING, "same")
        self.assertFalse(result)

    def test_force_transition_bypasses_validation(self):
        """force_transition ignora validação."""
        self.ctx.force_transition(ReadinessState.CRITICAL_ERROR, "critical failure")
        self.assertEqual(self.ctx.state, ReadinessState.CRITICAL_ERROR)
        self.assertEqual(self.ctx.error_count, 1)

        # De CRITICAL_ERROR só pode ir para STOPPING
        self.ctx.force_transition(ReadinessState.LOCAL_READY, "recovery")
        self.assertEqual(self.ctx.state, ReadinessState.LOCAL_READY)

    def test_update_component(self):
        """Atualização de componentes."""
        self.ctx.update_component("test_comp", ComponentStatus.HEALTHY, "working")
        comp = self.ctx.get_component("test_comp")
        self.assertIsNotNone(comp)
        self.assertEqual(comp.status, ComponentStatus.HEALTHY)
        self.assertEqual(comp.details, "working")

    def test_update_component_overwrites(self):
        """Atualização sobrescreve componente existente."""
        self.ctx.update_component("test_comp", ComponentStatus.HEALTHY, "first")
        self.ctx.update_component("test_comp", ComponentStatus.DEGRADED, "second")
        comp = self.ctx.get_component("test_comp")
        self.assertEqual(comp.status, ComponentStatus.DEGRADED)
        self.assertEqual(comp.details, "second")

    def test_get_overall_health_all_healthy(self):
        """Saúde geral HEALTHY quando todos componentes saudáveis."""
        self.ctx.update_component("a", ComponentStatus.HEALTHY)
        self.ctx.update_component("b", ComponentStatus.HEALTHY)
        self.assertEqual(self.ctx.get_overall_health(), ComponentStatus.HEALTHY)

    def test_get_overall_health_degraded(self):
        """Saúde geral DEGRADED se algum componente degradado."""
        self.ctx.update_component("a", ComponentStatus.HEALTHY)
        self.ctx.update_component("b", ComponentStatus.DEGRADED)
        self.assertEqual(self.ctx.get_overall_health(), ComponentStatus.DEGRADED)

    def test_get_overall_health_error(self):
        """Saúde geral ERROR se algum componente em erro."""
        self.ctx.update_component("a", ComponentStatus.HEALTHY)
        self.ctx.update_component("b", ComponentStatus.ERROR)
        self.assertEqual(self.ctx.get_overall_health(), ComponentStatus.ERROR)

    def test_get_overall_health_unavailable(self):
        """Saúde geral UNAVAILABLE se algum indisponível e nenhum error/degraded."""
        self.ctx.update_component("a", ComponentStatus.HEALTHY)
        self.ctx.update_component("b", ComponentStatus.UNAVAILABLE)
        self.assertEqual(self.ctx.get_overall_health(), ComponentStatus.UNAVAILABLE)

    def test_is_ready_for_launch(self):
        """Verifica prontidão para lançamento."""
        self.assertFalse(self.ctx.is_ready_for_launch())

        self.ctx.transition(ReadinessState.INITIALIZING, "init")
        self.assertFalse(self.ctx.is_ready_for_launch())

        self.ctx.transition(ReadinessState.LOCAL_READY, "local ready")
        self.assertTrue(self.ctx.is_ready_for_launch())

        self.ctx.transition(ReadinessState.GUI_SESSION_READY, "gui ready")
        self.assertTrue(self.ctx.is_ready_for_launch())

        self.ctx.transition(ReadinessState.CORE_CONNECTED, "core connected")
        self.assertTrue(self.ctx.is_ready_for_launch())

        self.ctx.transition(ReadinessState.DEGRADED, "degraded")
        self.assertFalse(self.ctx.is_ready_for_launch())

    def test_is_ready_for_core(self):
        """Verifica prontidão para Core."""
        self.ctx.transition(ReadinessState.INITIALIZING, "init")
        self.ctx.transition(ReadinessState.LOCAL_READY, "local ready")
        self.assertFalse(self.ctx.is_ready_for_core())

        self.ctx.transition(ReadinessState.GUI_SESSION_READY, "gui ready")
        self.assertTrue(self.ctx.is_ready_for_core())

        self.ctx.transition(ReadinessState.CORE_CONNECTED, "core connected")
        self.assertTrue(self.ctx.is_ready_for_core())

    def test_to_dict(self):
        """Serialização para dict."""
        self.ctx.transition(ReadinessState.INITIALIZING, "init")
        self.ctx.update_component("test", ComponentStatus.HEALTHY, "ok")

        d = self.ctx.to_dict()
        self.assertEqual(d["state"], "initializing")
        self.assertEqual(d["transition_count"], 1)
        self.assertEqual(d["error_count"], 0)
        self.assertIn("test", d["components"])
        self.assertIn("readiness_state", d["components"])


class TestReadinessSingleton(unittest.TestCase):
    """Testes para singleton de readiness."""

    def tearDown(self):
        reset_readiness_context()

    def test_singleton_returns_same_instance(self):
        """get_readiness_context retorna mesma instância."""
        ctx1 = get_readiness_context()
        ctx2 = get_readiness_context()
        self.assertIs(ctx1, ctx2)

    def test_reset_creates_new_instance(self):
        """reset_readiness_context cria nova instância."""
        ctx1 = get_readiness_context()
        reset_readiness_context()
        ctx2 = get_readiness_context()
        self.assertIsNot(ctx1, ctx2)


class TestValidTransitions(unittest.TestCase):
    """Testes exaustivos de transições válidas."""

    def setUp(self):
        reset_readiness_context()
        self.ctx = ReadinessContext()

    def tearDown(self):
        reset_readiness_context()

    def test_all_valid_transitions(self):
        """Testa todas as transições definidas como válidas."""
        valid_chain = [
            (ReadinessState.UNINITIALIZED, ReadinessState.INITIALIZING),
            (ReadinessState.INITIALIZING, ReadinessState.LOCAL_READY),
            (ReadinessState.LOCAL_READY, ReadinessState.GUI_SESSION_READY),
            (ReadinessState.GUI_SESSION_READY, ReadinessState.CORE_CONNECTED),
            (ReadinessState.CORE_CONNECTED, ReadinessState.DEGRADED),
            (ReadinessState.DEGRADED, ReadinessState.LOCAL_READY),
            (ReadinessState.LOCAL_READY, ReadinessState.STOPPING),
            (ReadinessState.STOPPING, ReadinessState.STOPPED),
        ]

        for from_state, to_state in valid_chain:
            # Forçar estado inicial
            self.ctx.force_transition(from_state, "test setup")
            result = self.ctx.transition(to_state, f"transition to {to_state.value}")
            self.assertTrue(result, f"Failed: {from_state.value} -> {to_state.value}")
            self.assertEqual(self.ctx.state, to_state)

    def test_degraded_recovery_paths(self):
        """Testa caminhos de recuperação de DEGRADED."""
        self.ctx.force_transition(ReadinessState.DEGRADED, "degraded")

        # DEGRADED pode recuperar para vários estados
        for target in [
            ReadinessState.LOCAL_READY,
            ReadinessState.GUI_SESSION_READY,
            ReadinessState.CORE_CONNECTED,
        ]:
            result = self.ctx.transition(target, "recovery")
            self.assertTrue(result)
            self.ctx.force_transition(ReadinessState.DEGRADED, "reset for next")


if __name__ == "__main__":
    unittest.main()