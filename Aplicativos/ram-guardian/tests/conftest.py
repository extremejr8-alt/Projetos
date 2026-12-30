"""
Fixtures e configuração compartilhada para testes.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest


@pytest.fixture
def temp_dir():
    """Diretório temporário para testes."""
    with tempfile.TemporaryDirectory() as tmp:
        yield Path(tmp)


@pytest.fixture
def sample_meminfo():
    """Conteúdo simulado de /proc/meminfo."""
    return """MemTotal:        3927456 kB
MemFree:          524288 kB
MemAvailable:    2100000 kB
Buffers:           50000 kB
Cached:           800000 kB
SwapCached:            0 kB
Active:          1200000 kB
Inactive:         900000 kB
Active(anon):     800000 kB
Inactive(anon):   300000 kB
Active(file):     400000 kB
Inactive(file):   600000 kB
Unevictable:           0 kB
Mlocked:               0 kB
SwapTotal:       2097152 kB
SwapFree:        2097152 kB
Dirty:                0 kB
Writeback:             0 kB
AnonPages:        800000 kB
Mapped:           200000 kB
Shmem:            300000 kB
KReclaimable:     200000 kB
Slab:             300000 kB
SReclaimable:     200000 kB
SUnreclaim:       100000 kB
KernelStack:       20000 kB
PageTables:        30000 kB
NFS_Unstable:          0 kB
Bounce:                0 kB
WritebackTmp:          0 kB
CommitLimit:     4060880 kB
Committed_AS:    2000000 kB
VmallocTotal:   263402880 kB
VmallocUsed:       10000 kB
VmallocChunk:          0 kB
Percpu:             1000 kB
HardwareCorrupted:     0 kB
AnonHugePages:         0 kB
ShmemHugePages:        0 kB
ShmemPmdMapped:        0 kB
FileHugePages:         0 kB
FilePmdMapped:         0 kB
HugePages_Total:       0
HugePages_Free:        0
HugePages_Rsvd:        0
HugePages_Surp:        0
HugePages_size:       2048 kB
DirectMap4k:      200000 kB
DirectMap2M:     3000000 kB
DirectMap1G:           0 kB
"""


@pytest.fixture
def sample_stat():
    """Conteúdo simulado de /proc/stat (linha cpu agregada)."""
    return "cpu  12345 678 9012 345678 123 45 67 89 10 11\n"


@pytest.fixture
def sample_pid_stat():
    """Conteúdo simulado de /proc/<pid>/stat."""
    # pid=1234, comm=(test_process), state=S, ppid=1, ...
    # utime=14=1000, stime=15=500, cutime=16=0, cstime=17=0, num_threads=20=4, starttime=22=1234567, rss=24=1000
    return "1234 (test_process) S 1 1234 1234 0 -1 4202496 0 0 0 0 1000 500 0 0 20 0 1 0 1234567 1000000 1000\n"


@pytest.fixture(autouse=True)
def reset_singletons():
    """Reseta singletons entre testes."""
    from ram_guardian.config import reset_config
    from ram_guardian.storage import reset_storage
    reset_config()
    reset_storage()
    yield
    reset_config()
    reset_storage()


@pytest.fixture
def test_config(temp_dir):
    """Configuração válida para testes de CPU/Memory."""
    from ram_guardian.config import Config
    
    yaml_content = f"""
read_only: true
monitoring:
  interval_seconds: 1
  collect_processes: true
  max_processes: 50
  include_threads: false
storage:
  path: "{temp_dir}/test.db"
  max_age_days: 0
  wal_mode: true
  connection_timeout: 5
logging:
  level: "DEBUG"
  path: "{temp_dir}/test.log"
  max_size_mb: 1
  backup_count: 1
  format: "simple"
  iso_timestamps: true
advanced:
  collection_timeout: 2
  db_retry_attempts: 1
  db_retry_backoff: 0.1
"""
    yaml_path = temp_dir / "test.yaml"
    yaml_path.write_text(yaml_content)
    
    return Config(yaml_path)
