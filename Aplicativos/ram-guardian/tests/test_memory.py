"""
Testes para coleta de memória (memory.py).
"""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from unittest.mock import mock_open, patch

import pytest

from ram_guardian.memory import MemoryCollector, MemorySample


class TestMemoryCollector:
    """Testes do MemoryCollector."""

    def test_collect_basic(self, sample_meminfo, test_config):
        """Coleta básica com todos os campos."""
        with patch("builtins.open", mock_open(read_data=sample_meminfo)):
            collector = MemoryCollector(test_config)
            sample = collector.collect()

        assert isinstance(sample, MemorySample)
        assert sample.total_kb == 3927456
        assert sample.free_kb == 524288
        assert sample.available_kb == 2100000  # do MemAvailable
        assert sample.buffers_kb == 50000
        assert sample.cached_kb == 800000 + 200000  # Cached + SReclaimable
        assert sample.swap_total_kb == 2097152
        assert sample.swap_free_kb == 2097152
        assert sample.ram_used_percent > 0
        assert sample.ram_used_percent < 100
        assert sample.swap_used_percent == 0.0  # swap livre = total
        assert sample.timestamp > 0

    def test_collect_missing_memavailable_fallback(self, test_config):
        """Fallback quando MemAvailable ausente."""
        meminfo_no_available = """MemTotal:        1000000 kB
MemFree:          200000 kB
Buffers:           50000 kB
Cached:           300000 kB
SReclaimable:     100000 kB
SwapTotal:       500000 kB
SwapFree:        500000 kB
"""
        with patch("builtins.open", mock_open(read_data=meminfo_no_available)):
            collector = MemoryCollector(test_config)
            sample = collector.collect()

        # available = free + buffers + cached + sreclaimable
        expected_available = 200000 + 50000 + 300000 + 100000
        assert sample.available_kb == expected_available
        assert sample.cached_kb == 300000 + 100000

    def test_collect_swap_zero(self, test_config):
        """Dispositivo sem swap (SwapTotal = 0)."""
        meminfo_no_swap = """MemTotal:        1000000 kB
MemFree:          200000 kB
MemAvailable:    500000 kB
Buffers:           50000 kB
Cached:           300000 kB
SwapTotal:       0 kB
SwapFree:        0 kB
"""
        with patch("builtins.open", mock_open(read_data=meminfo_no_swap)):
            collector = MemoryCollector(test_config)
            sample = collector.collect()

        assert sample.swap_total_kb == 0
        assert sample.swap_free_kb == 0
        assert sample.swap_used_percent is None  # None quando sem swap

    def test_collect_swap_partial(self, test_config):
        """Swap parcialmente usado."""
        meminfo_swap = """MemTotal:        1000000 kB
MemFree:          200000 kB
MemAvailable:    500000 kB
Buffers:           50000 kB
Cached:           300000 kB
SwapTotal:       1000000 kB
SwapFree:        500000 kB
"""
        with patch("builtins.open", mock_open(read_data=meminfo_swap)):
            collector = MemoryCollector(test_config)
            sample = collector.collect()

        assert sample.swap_used_percent == 50.0

    def test_collect_missing_required_field(self, test_config):
        """Erro quando campo obrigatório ausente."""
        meminfo_bad = """MemFree:          200000 kB
Buffers:           50000 kB
"""
        with patch("builtins.open", mock_open(read_data=meminfo_bad)):
            collector = MemoryCollector(test_config)
            with pytest.raises(ValueError, match="Campo obrigatório ausente"):
                collector.collect()

    def test_collect_negative_value(self, test_config):
        """Erro quando valor negativo."""
        meminfo_bad = """MemTotal:        -1000 kB
MemFree:          200000 kB
MemAvailable:    500000 kB
Buffers:           50000 kB
Cached:           300000 kB
SwapTotal:       0 kB
SwapFree:        0 kB
"""
        with patch("builtins.open", mock_open(read_data=meminfo_bad)):
            collector = MemoryCollector(test_config)
            with pytest.raises(ValueError, match="inválido"):
                collector.collect()

    def test_collect_zero_total(self, test_config):
        """Erro quando MemTotal = 0."""
        meminfo_bad = """MemTotal:        0 kB
MemFree:          200000 kB
MemAvailable:    500000 kB
Buffers:           50000 kB
Cached:           300000 kB
SwapTotal:       0 kB
SwapFree:        0 kB
"""
        with patch("builtins.open", mock_open(read_data=meminfo_bad)):
            collector = MemoryCollector(test_config)
            with pytest.raises(ValueError, match="MemTotal inválido"):
                collector.collect()

    def test_collect_available_exceeds_total(self, test_config):
        """Available não deve exceder total."""
        meminfo_bad = """MemTotal:        1000000 kB
MemFree:          200000 kB
MemAvailable:    1500000 kB
Buffers:           50000 kB
Cached:           300000 kB
SwapTotal:       0 kB
SwapFree:        0 kB
"""
        with patch("builtins.open", mock_open(read_data=meminfo_bad)):
            collector = MemoryCollector(test_config)
            sample = collector.collect()

        assert sample.available_kb == 1000000  # capped at total
        assert sample.ram_used_percent == 0.0

    def test_collect_os_error(self, test_config):
        """Erro de leitura do arquivo."""
        with patch("builtins.open", side_effect=OSError("Permission denied")):
            collector = MemoryCollector(test_config)
            with pytest.raises(OSError, match="Falha ao ler"):
                collector.collect()


class TestMemorySample:
    """Testes da dataclass MemorySample."""

    def test_immutable(self):
        """MemorySample é frozen (imutável)."""
        sample = MemorySample(
            total_kb=1000,
            free_kb=200,
            available_kb=500,
            buffers_kb=50,
            cached_kb=300,
            swap_total_kb=0,
            swap_free_kb=0,
            ram_used_percent=50.0,
            swap_used_percent=None,
            timestamp=1234567890.0,
        )
        with pytest.raises(FrozenInstanceError):
            sample.total_kb = 2000

    def test_percent_calculation(self):
        """Verifica cálculo de percentuais."""
        sample = MemorySample(
            total_kb=1000,
            free_kb=200,
            available_kb=500,
            buffers_kb=50,
            cached_kb=300,
            swap_total_kb=1000,
            swap_free_kb=500,
            ram_used_percent=50.0,
            swap_used_percent=50.0,
            timestamp=1234567890.0,
        )
        assert sample.ram_used_percent == 50.0
        assert sample.swap_used_percent == 50.0


def test_collect_memory_convenience(sample_meminfo, test_config):
    """Testa função de conveniência collect_memory."""
    # Set the config singleton by patching the module
    import ram_guardian.config as config_module
    from ram_guardian.config import reset_config
    from ram_guardian.memory import collect_memory

    config_module._config_instance = test_config

    try:
        with patch("builtins.open", mock_open(read_data=sample_meminfo)):
            sample = collect_memory()
    finally:
        reset_config()

    assert isinstance(sample, MemorySample)
    assert sample.total_kb == 3927456
