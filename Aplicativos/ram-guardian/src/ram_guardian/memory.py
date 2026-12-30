"""
Coleta de métricas de memória via /proc/meminfo.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .config import get_config


@dataclass(frozen=True)
class MemorySample:
    """Amostra de memória com valores brutos (kB) e percentuais calculados."""
    # Valores originais em kB (direto do /proc/meminfo)
    total_kb: int
    free_kb: int
    available_kb: int
    buffers_kb: int
    cached_kb: int
    swap_total_kb: int
    swap_free_kb: int
    
    # Percentuais calculados
    ram_used_percent: float
    swap_used_percent: Optional[float]
    
    # Timestamp Unix (segundos)
    timestamp: float


class MemoryCollector:
    """Coletor de métricas de memória."""
    
    MEMINFO_PATH = Path("/proc/meminfo")
    
    # Mapeamento de campos do /proc/meminfo para atributos
    FIELD_MAP = {
        "MemTotal": "total_kb",
        "MemFree": "free_kb",
        "MemAvailable": "available_kb",
        "Buffers": "buffers_kb",
        "Cached": "cached_kb",
        "SwapTotal": "swap_total_kb",
        "SwapFree": "swap_free_kb",
        # SReclaimable é parte do cache reclamável
        "SReclaimable": "sreclaimable_kb",
    }
    
    def __init__(self, config=None):
        self.config = config or get_config()
    
    def collect(self) -> MemorySample:
        """
        Coleta uma amostra de memória.
        
        Returns:
            MemorySample com valores brutos e percentuais.
            
        Raises:
            OSError: Se /proc/meminfo não puder ser lido.
            ValueError: Se valores essenciais estiverem ausentes ou inválidos.
        """
        raw = self._parse_meminfo()
        return self._compute_sample(raw)
    
    def _parse_meminfo(self) -> dict[str, int]:
        """Parseia /proc/meminfo e retorna dicionário com campos conhecidos."""
        raw = {}
        try:
            with open(self.MEMINFO_PATH, "r") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    # Formato: "MemTotal:       3927456 kB"
                    parts = line.split()
                    if len(parts) < 2:
                        continue
                    key = parts[0].rstrip(":")
                    if key in self.FIELD_MAP:
                        try:
                            value = int(parts[1])
                            raw[self.FIELD_MAP[key]] = value
                        except (ValueError, IndexError):
                            # Campo presente mas valor inválido - ignora
                            pass
        except OSError as e:
            raise OSError(f"Falha ao ler {self.MEMINFO_PATH}: {e}") from e
        
        return raw
    
    def _compute_sample(self, raw: dict[str, int]) -> MemorySample:
        """Calcula amostra a partir de valores brutos."""
        # Valida campos obrigatórios
        required = ["total_kb", "free_kb", "swap_total_kb", "swap_free_kb"]
        for field in required:
            if field not in raw:
                raise ValueError(f"Campo obrigatório ausente em /proc/meminfo: {field}")
            if raw[field] < 0:
                raise ValueError(f"Valor inválido (negativo) para {field}: {raw[field]}")
        
        total = raw["total_kb"]
        if total <= 0:
            raise ValueError(f"MemTotal inválido (<= 0): {total}")
        
        # MemAvailable: usa do kernel se disponível, senão fallback
        available = raw.get("available_kb")
        if available is None or available < 0:
            # Fallback: MemFree + Buffers + Cached + SReclaimable
            available = raw["free_kb"]
            for f in ("buffers_kb", "cached_kb", "sreclaimable_kb"):
                if f in raw and raw[f] > 0:
                    available += raw[f]
        
        # Garante que available não exceda total
        available = min(available, total)
        
        # Swap
        swap_total = raw["swap_total_kb"]
        swap_free = raw["swap_free_kb"]
        
        # Percentuais
        ram_used_percent = ((total - available) / total) * 100.0
        
        swap_used_percent = None
        if swap_total > 0:
            swap_used = swap_total - swap_free
            swap_used_percent = (swap_used / swap_total) * 100.0
        
        # Timestamp
        import time
        timestamp = time.time()
        
        return MemorySample(
            total_kb=total,
            free_kb=raw["free_kb"],
            available_kb=available,
            buffers_kb=raw.get("buffers_kb", 0),
            cached_kb=raw.get("cached_kb", 0) + raw.get("sreclaimable_kb", 0),
            swap_total_kb=swap_total,
            swap_free_kb=swap_free,
            ram_used_percent=ram_used_percent,
            swap_used_percent=swap_used_percent,
            timestamp=timestamp,
        )


def collect_memory() -> MemorySample:
    """Função de conveniência para coleta única."""
    collector = MemoryCollector()
    return collector.collect()
