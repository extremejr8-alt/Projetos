#!/bin/bash
set -euo pipefail

echo "=== FASE 1.5.2 - VALIDAÇÃO J4 ARMv7 ==="
echo "Data: $(date)"
echo ""

# 1. Verificar arquitetura
echo "1. ARQUITETURA:"
uname -m
python3 --version
python3 -c "import platform; print(platform.architecture())"
echo ""

# 2. Entrar no Debian PRoot
echo "2. ENTRANDO NO DEBIAN PROOT..."
echo "Execute manualmente: PROOT_NO_SECCOMP=1 proot-distro login debian"
echo "Depois execute este script dentro do Debian."
echo ""

# Comandos para executar DENTRO do Debian PRoot:
cat << 'INNER_EOF'

# ===== DENTRO DO DEBIAN PRoot (armv7l) =====

# 3. Verificar ambiente Debian
echo "3. AMBIENTE DEBIAN:"
uname -m
python3 --version
pip --version
echo ""

# 4. Criar checkout isolado
cd /root/flowengine-diag-tmp
rm -rf flowengine-phase152-validation
git clone -b feature/flowengine-phase1.5.2 git@github.com:extremejr8-alt/Projetos.git flowengine-phase152-validation
cd flowengine-phase152-validation/Aplicativos/FlowEngine
echo "Checkout: $(git rev-parse HEAD)"
echo ""

# 5. Criar venv isolado
python3 -m venv .venv --clear
source .venv/bin/activate
pip install --upgrade pip setuptools wheel
echo ""

# 6. Instalar dependências
echo "6. INSTALANDO DEPENDÊNCIAS..."
pip install -e .[test]
echo ""

# 7. Verificar dependências
echo "7. VERIFICAÇÃO DE DEPENDÊNCIAS:"
pip check
python3 -c "
import yaml; print(f'PyYAML: {yaml.__version__}, libyaml: {yaml.__with_libyaml__}')
import pydantic; print(f'Pydantic: {pydantic.VERSION}')
import pydantic_core; print(f'pydantic_core: {pydantic_core.__version__}')
import fastapi; print(f'FastAPI: {fastapi.__version__}')
import uvicorn; print(f'Uvicorn: {uvicorn.__version__}')
"
echo ""

# 8. Executar suíte completa
echo "8. EXECUTANDO SUÍTE COMPLETA (86 testes)..."
python -m pytest -q --tb=short
echo ""

# 9. Testes de API via live server
echo "9. TESTES DE API LIVE SERVER..."
cat > /tmp/test_api_live.py << 'PYEOF'
import tempfile
from pathlib import Path
from flowengine.core import Application
from flowengine.api import create_app
import uvicorn
import threading
import time
import httpx
import os

with tempfile.TemporaryDirectory() as tmp:
    tmp_path = Path(tmp)
    config = tmp_path / 'settings.yaml'
    config.write_text("storage:\n  sqlite_path: '" + str(tmp_path / 'api.db') + "'\nlogging:\n  file_path: '" + str(tmp_path / 'app.log') + "'\napi:\n  host: '127.0.0.1'\n  port: 18765\n", encoding='utf-8')
    
    app_state = Application(config, base_dir=tmp_path)
    app = create_app(app_state)
    
    def run_server():
        uvicorn.run(app, host='127.0.0.1', port=18765, log_level='warning')
    
    server_thread = threading.Thread(target=run_server, daemon=True)
    server_thread.start()
    time.sleep(3)
    
    VALID_YAML = """id: test-workflow
name: Test Workflow
version: "1"
nodes:
  - id: start
    type: core.start
    config: {}
  - id: end
    type: core.end
    config: {}
connections:
  - from: start
    to: end
"""
    try:
        with httpx.Client() as client:
            base = 'http://127.0.0.1:18765'
            
            # Health
            r = client.get(base + '/health', timeout=10)
            assert r.status_code == 200, f"/health: {r.status_code}"
            print(f"✓ /health: {r.status_code} - {r.json()}")
            
            # System info
            r = client.get(base + '/api/v1/system/info', timeout=10)
            assert r.status_code == 200, f"/system/info: {r.status_code}"
            print(f"✓ /api/v1/system/info: {r.status_code}")
            
            # POST /workflows
            r = client.post(base + '/api/v1/workflows', json={'id': 'wf1', 'name': 'Test', 'definition_yaml': VALID_YAML}, timeout=10)
            assert r.status_code == 201, f"POST /workflows: {r.status_code}"
            print(f"✓ POST /workflows: {r.status_code}")
            
            # GET /workflows
            r = client.get(base + '/api/v1/workflows', timeout=10)
            assert r.status_code == 200 and len(r.json()) == 1, f"GET /workflows: {r.status_code}"
            print(f"✓ GET /workflows: {r.status_code}, count={len(r.json())}")
            
            # GET /workflows/{id}
            r = client.get(base + '/api/v1/workflows/wf1', timeout=10)
            assert r.status_code == 200, f"GET /workflows/wf1: {r.status_code}"
            print(f"✓ GET /workflows/wf1: {r.status_code}")
            
            # PUT /workflows/{id}
            r = client.put(base + '/api/v1/workflows/wf1', json={'id': 'wf1', 'name': 'Updated', 'definition_yaml': VALID_YAML}, timeout=10)
            assert r.status_code == 200, f"PUT /workflows/wf1: {r.status_code}"
            print(f"✓ PUT /workflows/wf1: {r.status_code}")
            
            # POST /workflows/validate (valid)
            r = client.post(base + '/api/v1/workflows/validate', json={'definition_yaml': VALID_YAML}, timeout=10)
            assert r.status_code == 200 and r.json()['valid'], f"POST /validate valid: {r.status_code}"
            print(f"✓ POST /workflows/validate (valid): {r.status_code}, valid={r.json()['valid']}")
            
            # POST /workflows/validate (invalid)
            r = client.post(base + '/api/v1/workflows/validate', json={'definition_yaml': 'nodes: []'}, timeout=10)
            assert r.status_code == 200 and not r.json()['valid'], f"POST /validate invalid: {r.status_code}"
            print(f"✓ POST /workflows/validate (invalid): {r.status_code}, valid={r.json()['valid']}")
            
            # POST /workflows/validate (malformed YAML)
            r = client.post(base + '/api/v1/workflows/validate', json={'definition_yaml': '[invalid: yaml'}, timeout=10)
            assert r.status_code == 422, f"POST /validate malformed: {r.status_code}"
            print(f"✓ POST /workflows/validate (malformed): {r.status_code}")
            
            # GET /workflows/schema
            r = client.get(base + '/api/v1/workflows/schema', timeout=10)
            assert r.status_code == 200 and len(r.json()['node_types']) == 10, f"GET /schema: {r.status_code}"
            print(f"✓ GET /workflows/schema: {r.status_code}, node_types={len(r.json()['node_types'])}")
            
            # GET /docs
            r = client.get(base + '/docs', timeout=10)
            assert r.status_code == 200, f"GET /docs: {r.status_code}"
            print(f"✓ GET /docs: {r.status_code}")
            
            # DELETE /workflows/{id}
            r = client.delete(base + '/api/v1/workflows/wf1', timeout=10)
            assert r.status_code == 204, f"DELETE /workflows/wf1: {r.status_code}"
            print(f"✓ DELETE /workflows/wf1: {r.status_code}")
            
            # Verify deleted
            r = client.get(base + '/api/v1/workflows/wf1', timeout=10)
            assert r.status_code == 404, f"GET deleted: {r.status_code}"
            print(f"✓ GET /workflows/wf1 (deleted): {r.status_code}")
            
            # DELETE blocked by executions
            r = client.post(base + '/api/v1/workflows', json={'id': 'wf2', 'name': 'With Exec', 'definition_yaml': VALID_YAML}, timeout=10)
            r = client.post(base + '/api/v1/executions', json={'workflow_id': 'wf2', 'input_data': {'x': 1}}, timeout=10)
            r = client.delete(base + '/api/v1/workflows/wf2', timeout=10)
            assert r.status_code == 409, f"DELETE with exec: {r.status_code}"
            print(f"✓ DELETE /workflows/wf2 (with execution): {r.status_code}")
            
            print("\n=== TODOS OS 11 TESTES DE ENDPOINT PASSARAM ===")
        
    finally:
        app_state.stop()
        time.sleep(0.5)

PYEOF
python /tmp/test_api_live.py
echo ""

# 10. Memória
echo "10. MEDIÇÃO DE MEMÓRIA..."
cat > /tmp/test_memory.py << 'PYEOF'
import tempfile
from pathlib import Path
from flowengine.core import Application
from flowengine.api import create_app
import uvicorn
import threading
import time
import httpx
import os

# Usar /proc/self/status para RSS no Linux
def get_rss_mib():
    with open('/proc/self/status') as f:
        for line in f:
            if line.startswith('VmRSS:'):
                return int(line.split()[1]) / 1024
    return 0

with tempfile.TemporaryDirectory() as tmp:
    tmp_path = Path(tmp)
    config = tmp_path / 'settings.yaml'
    config.write_text("storage:\n  sqlite_path: '" + str(tmp_path / 'api.db') + "'\nlogging:\n  file_path: '" + str(tmp_path / 'app.log') + "'\napi:\n  host: '127.0.0.1'\n  port: 18766\n", encoding='utf-8')
    
    app_state = Application(config, base_dir=tmp_path)
    app = create_app(app_state)
    
    def run_server():
        uvicorn.run(app, host='127.0.0.1', port=18766, log_level='warning')
    
    server_thread = threading.Thread(target=run_server, daemon=True)
    server_thread.start()
    time.sleep(3)
    
    mem_idle = get_rss_mib()
    
    try:
        with httpx.Client() as client:
            VALID_YAML = """id: test-workflow
name: Test Workflow
version: "1"
nodes:
  - id: start
    type: core.start
    config: {}
  - id: task
    type: core.task
    config:
      command: echo hello
  - id: end
    type: core.end
    config: {}
connections:
  - from: start
    to: task
  - from: task
    to: end
"""
            for i in range(10):
                yaml_content = VALID_YAML.replace('test-workflow', f'test-workflow-{i}')
                r = client.post('http://127.0.0.1:18766/api/v1/workflows', json={'id': f'wf-{i}', 'name': f'Test {i}', 'definition_yaml': yaml_content}, timeout=10)
                assert r.status_code == 201
            
            mem_after = get_rss_mib()
            print(f"Memory: idle={mem_idle:.1f}MiB, after 10 workflows={mem_after:.1f}MiB, delta={mem_after-mem_idle:.1f}MiB")
            
            # RAM/swap info
            with open('/proc/meminfo') as f:
                meminfo = f.read()
            for line in meminfo.split('\n'):
                if any(x in line for x in ['MemTotal', 'MemAvailable', 'SwapTotal', 'SwapFree']):
                    print(line)
        
    finally:
        app_state.stop()
        time.sleep(0.5)

PYEOF
python /tmp/test_memory.py
echo ""

# 11. Verificar bind address
echo "11. VERIFICAÇÃO DE BIND (deve ser 127.0.0.1)..."
ss -tlnp | grep :1876 || echo "Porta não em uso no momento"
echo ""

# 12. Verificar execution.enabled
echo "12. VERIFICAÇÃO execution.enabled:"
grep -A2 "execution:" /root/flowengine-diag-tmp/flowengine-phase152-validation/Aplicativos/FlowEngine/config/settings.yaml
echo ""

# 13. Verificar banco de produção
echo "13. VERIFICAÇÃO BANCO DE PRODUÇÃO:"
ls -la /root/Projetos/Aplicativos/FlowEngine/data/ 2>/dev/null || echo "Diretório data não encontrado (ok)"
echo ""

# 14. Verificar serviços
echo "14. SERVIÇOS EXISTENTES:"
ps aux | grep -E '(n8n|waha|headroom|9router|tailscale)' | grep -v grep || echo "Nenhum serviço encontrado nos processos"
echo ""

echo "=== VALIDAÇÃO J4 ARMv7 CONCLUÍDA ==="
echo "Data: $(date)"

INNER_EOF

echo "=== INSTRUÇÕES ==="
echo "1. Execute: PROOT_NO_SECCOMP=1 proot-distro login debian"
echo "2. Dentro do Debian, execute os comandos mostrados acima (entre 'INNER_EOF')"
echo "3. Cole os resultados aqui para documentação"
