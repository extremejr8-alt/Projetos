import json
from argparse import Namespace
from unittest.mock import MagicMock, patch

from ram_guardian.cpu import CPUSample, ProcessCPUSample
from ram_guardian.main import cmd_collect
from ram_guardian.memory import MemorySample


def test_cli_rss_kb_uses_system_page_size(capsys):
    config = MagicMock()
    memory = MemorySample(1000, 100, 500, 10, 20, 0, 0, 50.0, None, 1.0)
    cpu = CPUSample(1, 0, 1, 1, 0, 0, 0, 0, 0, 0, None, 1.0, 1)
    process = ProcessCPUSample(7, "worker", 1, 1, 0, 0, 10, 1, 2, None, 1.0)
    memory_collector = MagicMock()
    memory_collector.collect.return_value = memory
    cpu_collector = MagicMock()
    cpu_collector.collect_all.return_value = (cpu, [process])
    args = Namespace(config=None, verbose=False, no_store=True, json=True)

    with patch("ram_guardian.main.get_config", return_value=config), \
         patch("ram_guardian.main.MemoryCollector", return_value=memory_collector), \
         patch("ram_guardian.main.CPUCollector", return_value=cpu_collector), \
         patch("os.sysconf", return_value=16384):
        assert cmd_collect(args) == 0

    output = json.loads(capsys.readouterr().out)
    assert output["processes"][0]["rss_kb"] == 32


def test_cli_analyze_rejects_zero_hours(capsys):
    from argparse import Namespace

    from ram_guardian.main import cmd_analyze
    args = Namespace(hours=0.0, config=None, limit=1000, json=False)
    assert cmd_analyze(args) == 2
    assert "hours" in capsys.readouterr().err


def test_cli_history_and_top_reject_non_positive_hours(capsys):
    from argparse import Namespace

    from ram_guardian.main import cmd_history, cmd_top
    history_args = Namespace(hours=-1.0, limit=10, type="all", config=None)
    top_args = Namespace(hours=0.0, limit=10, config=None)
    assert cmd_history(history_args) == 2
    assert "hours" in capsys.readouterr().err
    assert cmd_top(top_args) == 2
    assert "hours" in capsys.readouterr().err
