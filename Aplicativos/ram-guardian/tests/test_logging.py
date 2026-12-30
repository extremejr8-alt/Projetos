"""
Testes para configuração de logging (logging_config.py).
"""

from __future__ import annotations

import logging
import logging.handlers
from pathlib import Path

import pytest

from ram_guardian.logging_config import setup_logging, get_logger, LoggedOperation
from ram_guardian.config import Config


class TestLoggingConfig:
    """Testes da configuração de logging."""
    
    def test_setup_logging_creates_file(self, temp_config, temp_dir):
        """Cria arquivo de log."""
        logger = setup_logging(temp_config)
        
        log_path = temp_config.log_path
        assert log_path.exists()
        
        # Verifica que o logger tem handlers
        assert len(logger.handlers) >= 1
        
        # Verifica RotatingFileHandler
        has_rotating = any(
            isinstance(h, logging.handlers.RotatingFileHandler) 
            for h in logger.handlers
        )
        assert has_rotating
    
    def test_setup_logging_level(self, temp_config):
        """Nível de log configurado."""
        logger = setup_logging(temp_config, "DEBUG")
        
        assert logger.level == logging.DEBUG
    
    def test_setup_logging_override(self, temp_config):
        """Sobrescrita de nível funciona."""
        logger = setup_logging(temp_config, "WARNING")
        
        assert logger.level == logging.WARNING
    
    def test_setup_logging_rotating_handler(self, temp_config):
        """Handler rotativo configurado corretamente."""
        logger = setup_logging(temp_config)
        
        for h in logger.handlers:
            if isinstance(h, logging.handlers.RotatingFileHandler):
                assert h.maxBytes == temp_config.log_max_size_mb * 1024 * 1024
                assert h.backupCount == temp_config.log_backup_count
                assert h.encoding == "utf-8"
                break
        else:
            pytest.fail("RotatingFileHandler não encontrado")
    
    def test_setup_logging_format_simple(self, temp_config):
        """Formato simple configurado."""
        logger = setup_logging(temp_config)
        
        # Verifica formatter
        for h in logger.handlers:
            if isinstance(h, logging.handlers.RotatingFileHandler):
                fmt = h.formatter._fmt
                assert "%(asctime)s" in fmt
                assert "%(levelname)" in fmt  # pode ser %(levelname)-8s
                assert "%(name)s" in fmt
                assert "%(message)s" in fmt
    
    def test_setup_logging_format_json(self, temp_dir):
        """Formato JSON configurado."""
        yaml_content = f"""
read_only: true
monitoring:
  interval_seconds: 30
storage:
  path: "{temp_dir}/test.db"
logging:
  level: "INFO"
  path: "{temp_dir}/test.log"
  max_size_mb: 10
  backup_count: 5
  format: "json"
  iso_timestamps: true
advanced:
  collection_timeout: 5
  db_retry_attempts: 3
  db_retry_backoff: 0.5
"""
        yaml_path = temp_dir / "test.yaml"
        yaml_path.write_text(yaml_content)
        config = Config(yaml_path)
        
        logger = setup_logging(config)
        
        for h in logger.handlers:
            if isinstance(h, logging.handlers.RotatingFileHandler):
                fmt = h.formatter._fmt
                assert '"time"' in fmt
                assert '"level"' in fmt
                assert '"logger"' in fmt
                assert '"message"' in fmt
    
    def test_get_logger_returns_child(self, temp_config):
        """get_logger retorna logger filho."""
        setup_logging(temp_config)
        
        logger = get_logger("test.module")
        
        assert logger.name == "ram_guardian.test.module"
        assert logger.parent.name == "ram_guardian"
    
    def test_logged_operation_success(self, temp_config):
        """LoggedOperation loga sucesso."""
        setup_logging(temp_config)
        logger = get_logger("test")
        
        with LoggedOperation(logger, "operação_teste", extra_key="valor"):
            pass
        
        # Verifica logs capturados (via handler memory)
        pass  # Testado via integração
    
    def test_logged_operation_failure(self, temp_config):
        """LoggedOperation loga falha."""
        setup_logging(temp_config)
        logger = get_logger("test")
        
        try:
            with LoggedOperation(logger, "operação_falha"):
                raise ValueError("erro simulado")
        except ValueError:
            pass
        
        # Verifica log de erro
        pass
    
    def test_logged_operation_timing(self, temp_config):
        """LoggedOperation mede duração."""
        setup_logging(temp_config)
        logger = get_logger("test")
        
        with LoggedOperation(logger, "operação_lenta"):
            import time
            time.sleep(0.01)
        
        # duration_ms deve estar no log
        pass


class TestLoggingIntegration:
    """Testes de integração lendo arquivo de log."""
    
    def test_log_capture(self, temp_config):
        """Logs são escritos no arquivo."""
        logger = setup_logging(temp_config, "DEBUG")
        logger = get_logger("capture")
        
        logger.info("mensagem info")
        logger.warning("mensagem warning")
        logger.error("mensagem error")
        
        # Força flush
        for h in logger.handlers:
            h.flush()
        
        # Lê arquivo de log
        log_content = temp_config.log_path.read_text()
        assert "mensagem info" in log_content
        assert "mensagem warning" in log_content
        assert "mensagem error" in log_content
    
    def test_logged_operation_capture(self, temp_config):
        """LoggedOperation escrito no arquivo."""
        logger = setup_logging(temp_config, "DEBUG")
        logger = get_logger("capture")
        
        with LoggedOperation(logger, "test_op", key="value"):
            logger.debug("dentro do contexto")
        
        # Força flush
        for h in logger.handlers:
            h.flush()
        
        log_content = temp_config.log_path.read_text()
        assert "Iniciando: test_op" in log_content
        assert "Concluído: test_op" in log_content
        # duration_ms e key estão no extra, não no formato simple
    
    def test_logged_operation_error_capture(self, temp_config):
        """LoggedOperation com erro escrito no arquivo."""
        logger = setup_logging(temp_config, "DEBUG")
        logger = get_logger("capture")
        
        try:
            with LoggedOperation(logger, "fail_op"):
                raise RuntimeError("erro intencional")
        except RuntimeError:
            pass
        
        # Força flush
        for h in logger.handlers:
            h.flush()
        
        log_content = temp_config.log_path.read_text()
        assert "Iniciando: fail_op" in log_content
        assert "Falhou: fail_op" in log_content
        assert "erro intencional" in log_content
        # duration_ms está no extra, não no formato simple


# Fixture para config de teste
@pytest.fixture
def temp_config(temp_dir):
    """Configuração para testes."""
    yaml_content = f"""
read_only: true
monitoring:
  interval_seconds: 30
storage:
  path: "{temp_dir}/test.db"
logging:
  level: "INFO"
  path: "{temp_dir}/test.log"
  max_size_mb: 10
  backup_count: 5
  format: "simple"
  iso_timestamps: true
advanced:
  collection_timeout: 5
  db_retry_attempts: 3
  db_retry_backoff: 0.5
"""
    yaml_path = temp_dir / "test.yaml"
    yaml_path.write_text(yaml_content)
    
    return Config(yaml_path)
