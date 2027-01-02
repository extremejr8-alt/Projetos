"""
Testes para coleta de CPU (cpu.py).
"""

from __future__ import annotations

import subprocess
from io import StringIO
from unittest.mock import MagicMock, mock_open, patch

import pytest

from ram_guardian.cpu import (
    CPU_SOURCE_PROC_STAT,
    CPU_SOURCE_TOP,
    CPU_SOURCE_UNAVAILABLE,
    CPU_SOURCE_UNKNOWN,
    CPUCollector,
    CPUSample,
    ProcessCPUSample,
    _CPUState,
    _ProcessCPUState,
    collect_cpu_global,
    collect_cpu_processes,
)


class TestCPUCollectorGlobal:
    """Testes de CPU global."""

    def test_collect_first_sample_returns_none_percent(self, sample_stat, test_config):
        """Primeira amostra retorna usage_percent = None."""
        with patch("builtins.open", mock_open(read_data=sample_stat)):
            with patch("os.sched_getaffinity", return_value={0, 1, 2, 3}):
                collector = CPUCollector(test_config)
                sample = collector.collect_global()

        assert isinstance(sample, CPUSample)
        assert sample.usage_percent is None
        assert sample.num_cpus == 4
        assert sample.user == 12345
        assert sample.nice == 678
        assert sample.source == CPU_SOURCE_PROC_STAT

    def test_collect_second_sample_calculates_percent(self, test_config):
        """Segunda amostra calcula percentual (100% busy)."""
        stat1 = "cpu  1000 0 0 9000 0 0 0 0 0 0\n"
        stat2 = "cpu  1100 0 0 9000 0 0 0 0 0 0\n"

        file_contents = [stat1, stat2]
        call_count = [0]

        def mock_open_func(*args, **kwargs):
            call_count[0] += 1
            return StringIO(file_contents[call_count[0] - 1])

        with patch("builtins.open", side_effect=mock_open_func):
            with patch("os.sched_getaffinity", return_value={0}):
                collector = CPUCollector(test_config)
                sample1 = collector.collect_global()
                sample2 = collector.collect_global()

        assert sample1.usage_percent is None
        assert sample2.usage_percent == 100.0

    def test_collect_partial_cpu_usage(self, test_config):
        """Uso parcial de CPU (50%)."""
        stat1 = "cpu  1000 0 0 9000 0 0 0 0 0 0\n"
        stat2 = "cpu  1050 0 0 9050 0 0 0 0 0 0\n"

        file_contents = [stat1, stat2]
        call_count = [0]

        def mock_open_func(*args, **kwargs):
            call_count[0] += 1
            return StringIO(file_contents[call_count[0] - 1])

        with patch("builtins.open", side_effect=mock_open_func):
            with patch("os.sched_getaffinity", return_value={0}):
                collector = CPUCollector(test_config)
                collector.collect_global()
                sample = collector.collect_global()

        assert sample.usage_percent == 50.0

    def test_collect_idle_only(self, test_config):
        """CPU 100% idle (0% usage)."""
        stat1 = "cpu  1000 0 0 9000 0 0 0 0 0 0\n"
        stat2 = "cpu  1000 0 0 9100 0 0 0 0 0 0\n"

        file_contents = [stat1, stat2]
        call_count = [0]

        def mock_open_func(*args, **kwargs):
            call_count[0] += 1
            return StringIO(file_contents[call_count[0] - 1])

        with patch("builtins.open", side_effect=mock_open_func):
            with patch("os.sched_getaffinity", return_value={0}):
                collector = CPUCollector(test_config)
                collector.collect_global()
                sample = collector.collect_global()

        assert sample.usage_percent == 0.0

    def test_collect_negative_delta_returns_none(self, test_config):
        """Delta negativo (wrap/contador regressivo) retorna None."""
        stat1 = "cpu  1000 0 0 9000 0 0 0 0 0 0\n"
        stat2 = "cpu  500 0 0 9500 0 0 0 0 0 0\n"

        file_contents = [stat1, stat2]
        call_count = [0]

        def mock_open_func(*args, **kwargs):
            call_count[0] += 1
            return StringIO(file_contents[call_count[0] - 1])

        with patch("builtins.open", side_effect=mock_open_func):
            with patch("os.sched_getaffinity", return_value={0}):
                collector = CPUCollector(test_config)
                collector.collect_global()
                sample = collector.collect_global()

        assert sample.usage_percent is None

    def test_collect_global_falls_back_to_top(self, test_config):
        """Usa Toybox top quando /proc/stat não pode ser lido."""
        top_output = "800%cpu   100%user   0%nice   0%sys 700%idle   0%iow   0%irq   0%sirq   0%host\n"
        with patch("builtins.open", side_effect=PermissionError("denied")):
            with patch("subprocess.run", return_value=MagicMock(stdout=top_output)):
                with patch("os.sched_getaffinity", return_value=set(range(8))):
                    collector = CPUCollector(test_config)
                    sample = collector.collect_global()

        assert sample.usage_percent == 12.5
        assert sample.num_cpus == 8
        assert sample.source == CPU_SOURCE_TOP
        assert sample.user is None

    @pytest.mark.parametrize(
        "stat_error",
        [
            FileNotFoundError("missing"),
            PermissionError("denied"),
            OSError("io failure"),
        ],
    )
    def test_proc_stat_availability_errors_use_top_fallback(
        self, test_config, stat_error
    ):
        top_output = "800%cpu   100%user   0%nice   0%sys 700%idle   0%iow   0%irq   0%sirq   0%host\n"
        with patch("builtins.open", side_effect=stat_error):
            with patch("subprocess.run", return_value=MagicMock(stdout=top_output)):
                sample = CPUCollector(test_config).collect_global()
        assert sample.source == CPU_SOURCE_TOP
        assert sample.user is None
        assert sample.usage_percent == 12.5

    def test_top_failure_returns_explicit_unavailable(self, test_config):
        with patch("builtins.open", side_effect=PermissionError("denied")):
            with patch("subprocess.run", side_effect=OSError("top io failure")):
                sample = CPUCollector(test_config).collect_global()
        assert sample.source == CPU_SOURCE_UNAVAILABLE
        assert sample.usage_percent is None
        assert "top io failure" in sample.error

    def test_unexpected_stat_value_error_is_not_availability_fallback(
        self, test_config
    ):
        with (
            patch.object(
                CPUCollector, "_parse_stat", side_effect=ValueError("bad format")
            ),
            pytest.raises(ValueError, match="bad format"),
        ):
            CPUCollector(test_config).collect_global()

    def test_collect_invalid_format(self, test_config):
        """Formato inválido em /proc/stat."""
        with patch("builtins.open", mock_open(read_data="invalid format\n")):
            collector = CPUCollector(test_config)
            with pytest.raises(ValueError, match="Formato inesperado"):
                collector.collect_global()

    def test_collect_invalid_counter_is_not_replaced_by_zero(self, test_config):
        with (
            patch("builtins.open", mock_open(read_data="cpu nope 1 2 3 4 5 6\n")),
            pytest.raises(ValueError, match="Valor inválido"),
        ):
            CPUCollector(test_config).collect_global()


class TestCPUCollectorProcess:
    """Testes de CPU por processo."""

    def test_collect_no_processes(self, test_config):
        """Sem processos retorna lista vazia."""
        with patch("pathlib.Path.iterdir", return_value=[]):
            collector = CPUCollector(test_config)
            samples = collector.collect_processes()

        assert samples == []

    def test_collect_process_basic(self, sample_pid_stat, test_config):
        """Coleta básica de processo."""
        proc_dir = MagicMock()
        proc_dir.name = "1234"
        proc_dir.is_dir.return_value = True

        # Mock the stat file path - return a string path
        stat_path = "/proc/1234/stat"
        proc_dir.__truediv__ = lambda self, x: stat_path if x == "stat" else MagicMock()

        # Mock open to return our test data when the stat path is opened
        stat_file = StringIO(sample_pid_stat)

        def mock_open_func(path, *args, **kwargs):
            if path == stat_path:
                return stat_file
            return mock_open().return_value

        with (
            patch("pathlib.Path.iterdir", return_value=[proc_dir]),
            patch("builtins.open", side_effect=mock_open_func),
            patch("os.sysconf", return_value=100),
        ):
            collector = CPUCollector(test_config)
            samples = collector.collect_processes()

        assert len(samples) == 1
        s = samples[0]
        assert s.pid == 1234
        assert s.name == "test_process"
        assert s.utime == 1000
        assert s.stime == 500
        assert s.num_threads == 1
        assert s.rss_pages == 1000
        assert s.cpu_percent is None

    def test_rss_bytes_uses_system_page_size(self, test_config):
        sample = ProcessCPUSample(1234, "p", 1, 2, 0, 0, 10, 1, 3, None, 1.0)
        with patch("os.sysconf", return_value=16384):
            assert sample.rss_bytes == 49152

    def test_collect_process_calculates_percent(self, test_config):
        """Segunda amostra calcula %CPU."""
        stat1 = "1234 (test) S 1 1 1 0 -1 0 0 0 0 0 1000 500 0 0 4 0 1 0 1234567 1000000 1000 0\n"
        stat2 = "1234 (test) S 1 1 1 0 -1 0 0 0 0 0 2000 1000 0 0 4 0 1 0 1234567 1000000 1000 0\n"

        proc_dir = MagicMock()
        proc_dir.name = "1234"
        proc_dir.is_dir.return_value = True
        stat_path = "/proc/1234/stat"
        proc_dir.__truediv__ = lambda self, x: stat_path if x == "stat" else MagicMock()

        file_contents = [stat1, stat2]
        call_count = [0]

        def mock_open_func(path, *args, **kwargs):
            if path == stat_path:
                call_count[0] += 1
                return StringIO(file_contents[call_count[0] - 1])
            return mock_open().return_value

        with (
            patch("pathlib.Path.iterdir", return_value=[proc_dir]),
            patch("builtins.open", side_effect=mock_open_func),
            patch("os.sysconf", return_value=100),
            patch("time.time", side_effect=[1000.0, 1001.0]),
        ):
            collector = CPUCollector(test_config)
            samples1 = collector.collect_processes()
            samples2 = collector.collect_processes()

        assert len(samples1) == 1
        assert samples1[0].cpu_percent is None
        assert len(samples2) == 1
        assert samples2[0].cpu_percent == 1500.0

    def test_collect_pid_reuse_detected(self, test_config):
        """PID reutilizado (starttime diferente) trata como novo processo."""
        stat1 = "1234 (old) S 1 1 1 0 -1 0 0 0 0 0 1000 500 0 0 4 0 1 0 1000 1000000 1000 0\n"
        stat2 = "1234 (new) S 1 1 1 0 -1 0 0 0 0 0 1000 500 0 0 4 0 1 0 2000 1000000 1000 0\n"

        proc_dir = MagicMock()
        proc_dir.name = "1234"
        proc_dir.is_dir.return_value = True
        stat_path = "/proc/1234/stat"
        proc_dir.__truediv__ = lambda self, x: stat_path if x == "stat" else MagicMock()

        file_contents = [stat1, stat2]
        call_count = [0]

        def mock_open_func(path, *args, **kwargs):
            if path == stat_path:
                call_count[0] += 1
                return StringIO(file_contents[call_count[0] - 1])
            return mock_open().return_value

        with patch("pathlib.Path.iterdir", return_value=[proc_dir]):
            with patch("builtins.open", side_effect=mock_open_func):
                with patch("os.sysconf", return_value=100):
                    collector = CPUCollector(test_config)
                    samples1 = collector.collect_processes()
                    samples2 = collector.collect_processes()

        assert len(samples1) == 1
        assert samples1[0].name == "old"
        assert samples1[0].cpu_percent is None
        assert len(samples2) == 1
        assert samples2[0].name == "new"
        assert samples2[0].cpu_percent is None

    def test_collect_process_terminated_removed(self, sample_pid_stat, test_config):
        """Processo encerrado é removido do estado."""
        proc_dir = MagicMock()
        proc_dir.name = "1234"
        proc_dir.is_dir.return_value = True
        stat_path = "/proc/1234/stat"
        proc_dir.__truediv__ = lambda self, x: stat_path if x == "stat" else MagicMock()

        stat_file = StringIO(sample_pid_stat)

        def mock_open_func(path, *args, **kwargs):
            if path == stat_path:
                return stat_file
            return mock_open().return_value

        with patch("pathlib.Path.iterdir", return_value=[proc_dir]):
            with patch("builtins.open", side_effect=mock_open_func):
                with patch("os.sysconf", return_value=100):
                    collector = CPUCollector(test_config)
                    collector.collect_processes()

        # Agora sem processos
        with (
            patch("pathlib.Path.iterdir", return_value=[]),
            patch("os.sysconf", return_value=100),
        ):
            samples = collector.collect_processes()

        assert samples == []
        assert len(collector._process_state.last) == 0

    def test_collect_invalid_pid_dir_skipped(self, test_config):
        """Diretórios não-numéricos são ignorados."""
        proc_dir = MagicMock()
        proc_dir.name = "self"
        proc_dir.is_dir.return_value = True

        with patch("pathlib.Path.iterdir", return_value=[proc_dir]):
            collector = CPUCollector(test_config)
            samples = collector.collect_processes()

        assert samples == []

    def test_collect_permission_error_skipped(self, test_config):
        """Erro de permissão é ignorado (fail-soft)."""
        proc_dir = MagicMock()
        proc_dir.name = "1234"
        proc_dir.is_dir.return_value = True
        stat_path = "/proc/1234/stat"
        proc_dir.__truediv__ = lambda self, x: stat_path if x == "stat" else MagicMock()

        with (
            patch("pathlib.Path.iterdir", return_value=[proc_dir]),
            patch("builtins.open", side_effect=PermissionError("denied")),
        ):
            collector = CPUCollector(test_config)
            samples = collector.collect_processes()

        assert samples == []


class TestCPUState:
    """Testes das classes de estado interno."""

    def test_cpu_state_reset(self):
        """Reset limpa estado."""
        state = _CPUState()
        state.last = CPUSample(1, 2, 3, 4, 5, 6, 7, 8, 9, 10, None, 1000.0, 4)
        state.reset()
        assert state.last is None

    def test_process_state_reset(self):
        """Reset limpa estado de processos."""
        state = _ProcessCPUState()
        sample = ProcessCPUSample(1, "t", 1, 2, 3, 4, 100, 4, 100, None, 1000.0)
        state.last[1] = (sample, 1000.0)
        state.reset()
        assert len(state.last) == 0

    def test_process_state_remove_stale(self):
        """Remove PIDs não mais presentes."""
        state = _ProcessCPUState()
        sample = ProcessCPUSample(1, "t", 1, 2, 3, 4, 100, 4, 100, None, 1000.0)
        state.last[1] = (sample, 1000.0)
        state.last[2] = (sample, 1000.0)
        state.remove_stale({1})
        assert 1 in state.last
        assert 2 not in state.last


class TestConvenienceFunctions:
    """Testes das funções de conveniência."""

    def test_collect_cpu_global(self, sample_stat, test_config):
        with (
            patch("builtins.open", mock_open(read_data=sample_stat)),
            patch("os.sched_getaffinity", return_value={0}),
        ):
            sample = collect_cpu_global(test_config)
        assert isinstance(sample, CPUSample)

    def test_collect_cpu_processes(self, sample_pid_stat, test_config):
        proc_dir = MagicMock()
        proc_dir.name = "1234"
        proc_dir.is_dir.return_value = True
        stat_path = "/proc/1234/stat"
        proc_dir.__truediv__ = lambda self, x: stat_path if x == "stat" else MagicMock()

        stat_file = StringIO(sample_pid_stat)

        def mock_open_func(path, *args, **kwargs):
            if path == stat_path:
                return stat_file
            return mock_open().return_value

        with (
            patch("pathlib.Path.iterdir", return_value=[proc_dir]),
            patch("builtins.open", side_effect=mock_open_func),
            patch("os.sysconf", return_value=100),
        ):
            samples = collect_cpu_processes(test_config)
        assert len(samples) == 1


# Fixture para sample_stat se não definido no conftest
@pytest.fixture
def sample_stat():
    return "cpu  12345 678 9012 345678 123 45 67 89 10 11\n"


@pytest.fixture
def sample_pid_stat():
    return "1234 (test_process) S 1 1234 1234 0 -1 4202496 0 0 0 0 1000 500 0 0 20 0 1 0 1234567 1000000 1000 0\n"


@pytest.mark.parametrize(
    "side_effect",
    [
        FileNotFoundError("top"),
        subprocess.TimeoutExpired(["top"], 1),
    ],
)
def test_top_failure_is_explicitly_unavailable(test_config, side_effect):
    with (
        patch("builtins.open", side_effect=PermissionError("denied")),
        patch("subprocess.run", side_effect=side_effect),
    ):
        sample = CPUCollector(test_config).collect_global()
    assert sample.source == CPU_SOURCE_UNAVAILABLE
    assert sample.usage_percent is None
    assert all(
        value is None
        for value in (
            sample.user,
            sample.nice,
            sample.system,
            sample.idle,
            sample.iowait,
            sample.irq,
            sample.softirq,
            sample.steal,
            sample.guest,
            sample.guest_nice,
        )
    )


@pytest.mark.parametrize("output", ["", "not top output", "800%cpu bad"])
def test_invalid_top_output_is_unavailable(test_config, output):
    with (
        patch("builtins.open", side_effect=PermissionError("denied")),
        patch("subprocess.run", return_value=MagicMock(stdout=output)),
    ):
        sample = CPUCollector(test_config).collect_global()
    assert sample.source == CPU_SOURCE_UNAVAILABLE
    assert sample.usage_percent is None


def test_top_sample_never_uses_jiffy_delta():
    state = _CPUState()
    top1 = CPUSample(
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        10.0,
        1.0,
        4,
        CPU_SOURCE_TOP,
    )
    top2 = CPUSample(
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        20.0,
        2.0,
        4,
        CPU_SOURCE_TOP,
    )
    assert state.update(top1).usage_percent == 10.0
    assert state.update(top2).usage_percent == 20.0
    assert state.last is None


def test_default_cpu_source_is_unknown():
    sample = CPUSample(1, 2, 3, 4, 5, 6, 7, 8, 9, 10, None, 1.0, 1)
    assert sample.source == CPU_SOURCE_UNKNOWN


def test_collect_processes_assigns_one_snapshot_timestamp(test_config):
    """All process observations from one scan share an exact timestamp."""
    from ram_guardian.cpu import ProcessCPUSample

    first = MagicMock()
    first.name = "101"
    first.is_dir.return_value = True
    second = MagicMock()
    second.name = "202"
    second.is_dir.return_value = True

    samples = [
        ProcessCPUSample(101, "one", 1, 1, 0, 0, 100, 1, 1000, None, 10.0),
        ProcessCPUSample(202, "two", 1, 1, 0, 0, 200, 1, 3000, None, 11.0),
    ]
    with (
        patch("pathlib.Path.iterdir", return_value=[first, second]),
        patch.object(CPUCollector, "_parse_process_stat", side_effect=samples),
    ):
        collector = CPUCollector(test_config)
        observed = collector.collect_processes()

    assert len(observed) == 2
    assert observed[0].timestamp == observed[1].timestamp
    assert observed[0].timestamp == 11.0
