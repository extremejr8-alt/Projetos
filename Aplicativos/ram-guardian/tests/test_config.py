"""
Testes para configuração (config.py).
"""

from __future__ import annotations

from pathlib import Path
import pytest

from ram_guardian.config import Config, ConfigError, get_config, reset_config


class TestConfig:
    """Testes da classe Config."""
    
    def test_load_valid_yaml(self, temp_config):
        """Carrega YAML válido."""
        config = temp_config
        
        assert config.read_only is True
        assert config.monitoring_interval == 1
        assert config.collect_processes is True
        assert config.max_processes == 10
        assert config.storage_path.name == "test.db"
        assert config.log_level == "DEBUG"
    
    def test_defaults_applied(self, temp_dir):
        """Defaults aplicados quando não no YAML."""
        yaml_content = """
read_only: true
monitoring:
  interval_seconds: 60
storage:
  path: "data/db.sqlite"
logging:
  level: "WARNING"
"""
        yaml_path = temp_dir / "minimal.yaml"
        yaml_path.write_text(yaml_content)
        
        config = Config(yaml_path)
        
        # Defaults
        assert config.max_processes == 50
        assert config.include_threads is False
        assert config.max_age_days == 30
        assert config.wal_mode is True
        assert config.log_format == "simple"
        assert config.log_iso_timestamps is True
        assert config.collection_timeout == 5
    
    def test_read_only_true_required(self, temp_dir):
        """read_only: true é obrigatório."""
        yaml_content = """
read_only: false
monitoring:
  interval_seconds: 30
"""
        yaml_path = temp_dir / "bad.yaml"
        yaml_path.write_text(yaml_content)
        
        with pytest.raises(ConfigError, match="read_only: true"):
            Config(yaml_path)
    
    def test_read_only_missing_error(self, temp_dir):
        """read_only ausente causa erro."""
        yaml_content = """
monitoring:
  interval_seconds: 30
"""
        yaml_path = temp_dir / "bad.yaml"
        yaml_path.write_text(yaml_content)
        
        with pytest.raises(ConfigError, match="read_only: true"):
            Config(yaml_path)
    
    def test_interval_validation_positive(self, temp_dir):
        """Intervalo deve ser positivo."""
        yaml_content = """
read_only: true
monitoring:
  interval_seconds: 0
"""
        yaml_path = temp_dir / "bad.yaml"
        yaml_path.write_text(yaml_content)
        
        with pytest.raises(ConfigError, match="deve ser >="):
            Config(yaml_path)
    
    def test_interval_validation_type(self, temp_dir):
        """Intervalo deve ser inteiro."""
        yaml_content = """
read_only: true
monitoring:
  interval_seconds: "30"
"""
        yaml_path = temp_dir / "bad.yaml"
        yaml_path.write_text(yaml_content)
        
        with pytest.raises(ConfigError, match="tipo inválido"):
            Config(yaml_path)
    
    def test_log_level_validation(self, temp_dir):
        """Nível de log deve ser válido."""
        yaml_content = """
read_only: true
monitoring:
  interval_seconds: 30
logging:
  level: "INVALID"
"""
        yaml_path = temp_dir / "bad.yaml"
        yaml_path.write_text(yaml_content)
        
        with pytest.raises(ConfigError, match="nível inválido"):
            Config(yaml_path)
    
    def test_log_format_validation(self, temp_dir):
        """Formato de log deve ser válido."""
        yaml_content = """
read_only: true
monitoring:
  interval_seconds: 30
logging:
  format: "xml"
"""
        yaml_path = temp_dir / "bad.yaml"
        yaml_path.write_text(yaml_content)
        
        with pytest.raises(ConfigError, match="formato inválido"):
            Config(yaml_path)
    
    def test_max_size_validation(self, temp_dir):
        """Tamanho máximo deve ser >= 1."""
        yaml_content = """
read_only: true
monitoring:
  interval_seconds: 30
logging:
  max_size_mb: 0
"""
        yaml_path = temp_dir / "bad.yaml"
        yaml_path.write_text(yaml_content)
        
        with pytest.raises(ConfigError, match="deve ser >="):
            Config(yaml_path)
    
    def test_path_resolution_relative(self, temp_dir):
        """Caminhos relativos resolvidos corretamente (relativo ao dir do YAML)."""
        yaml_content = f"""
read_only: true
monitoring:
  interval_seconds: 30
storage:
  path: "data/custom.db"
logging:
  path: "logs/custom.log"
"""
        yaml_path = temp_dir / "test.yaml"
        yaml_path.write_text(yaml_content)
        
        config = Config(yaml_path)
        
        # Resolvido relativo ao diretório do arquivo YAML
        assert config.storage_path == (temp_dir / "data/custom.db").resolve()
        assert config.log_path == (temp_dir / "logs/custom.log").resolve()
    
    def test_path_resolution_absolute(self, temp_dir):
        """Caminhos absolutos mantidos."""
        abs_db = temp_dir / "absolute.db"
        abs_log = temp_dir / "absolute.log"
        
        yaml_content = f"""
read_only: true
monitoring:
  interval_seconds: 30
storage:
  path: "{abs_db}"
logging:
  path: "{abs_log}"
"""
        yaml_path = temp_dir / "test.yaml"
        yaml_path.write_text(yaml_content)
        
        config = Config(yaml_path)
        
        assert config.storage_path == abs_db.resolve()
        assert config.log_path == abs_log.resolve()
    
    def test_file_not_found(self, temp_dir):
        """Erro quando arquivo não existe."""
        with pytest.raises(ConfigError, match="não encontrado"):
            Config(temp_dir / "nonexistent.yaml")
    
    def test_to_dict_excludes_internal(self, temp_config):
        """to_dict exclui chaves internas."""
        d = temp_config.to_dict()
        
        # Verifica recursivamente
        def check_no_underscore(obj):
            if isinstance(obj, dict):
                for k, v in obj.items():
                    assert not k.startswith("_"), f"Chave interna encontrada: {k}"
                    check_no_underscore(v)
        
        check_no_underscore(d)
        assert "storage" in d
        assert "logging" in d
    
    def test_singleton_get_config(self, temp_config):
        """get_config retorna singleton."""
        reset_config()
        
        # Precisa mockar o caminho padrão
        import ram_guardian.config as cfg_module
        original_find = cfg_module.Config._find_config
        
        def mock_find(self):
            return temp_config._config_path
        
        cfg_module.Config._find_config = mock_find
        
        try:
            c1 = get_config()
            c2 = get_config()
            assert c1 is c2
        finally:
            cfg_module.Config._find_config = original_find
            reset_config()


# Fixture para config de teste
@pytest.fixture
def temp_config(temp_dir):
    yaml_content = f"""
read_only: true
monitoring:
  interval_seconds: 1
  collect_processes: true
  max_processes: 10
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
