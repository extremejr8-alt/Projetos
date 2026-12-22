# Procedimento Operacional — Troca da Master Key (FlowEngine 1.9.3+)

> **Crítico**: A Master Key **nunca** é armazenada no banco de dados ou no repositório. Perda da Master Key = perda irreversível de todas as credenciais criptografadas.

---

## 1. Visão Geral

A troca da Master Key é realizada via **migração atômica** (`migrate_master_key()`):

1. Descriptografa **todas** as KEKs existentes com a Master Key antiga (usando parâmetros Scrypt históricos armazenados no DB)
2. Re-criptografa cada KEK com a **nova** Master Key (novo salt, parâmetros atuais)
3. Atualiza todas as versões de chave em **transação única** (`BEGIN IMMEDIATE`)
4. DEKs e valores de credenciais permanecem **inalterados**

Após a migração, a aplicação deve ser **reiniciada** com a nova Master Key na variável de ambiente.

---

## 2. Pré-requisitos

- Acesso ao servidor/container onde o FlowEngine roda
- Permissão para parar/iniciar o processo da aplicação
- Backup do arquivo SQLite (arquivo `.db`)
- Nova Master Key gerada de forma segura (32+ bytes, alta entropia)

---

## 3. Geração da Nova Master Key

```bash
# Opção 1: openssl (recomendado)
openssl rand -base64 48

# Opção 2: Python (se openssl não disponível)
python3 -c "import secrets; print(secrets.token_urlsafe(48))"

# Opção 3: /dev/urandom (Linux)
head -c 48 /dev/urandom | base64
```

**Armazene a nova Master Key em local seguro** (gerenciador de segredos, HSM, vault). **Não a salve em arquivos de configuração, .env, ou repositório Git.**

---

## 4. Backup do Banco de Dados

```bash
# Pare a aplicação ANTES do backup (garante consistência)
systemctl stop flowengine  # ou docker stop, etc.

# Backup do arquivo SQLite
cp /path/to/flowengine.db /path/to/backups/flowengine.db.$(date +%Y%m%d-%H%M%S).bak

# Verifique integridade do backup
sqlite3 /path/to/backups/flowengine.db.bak "PRAGMA integrity_check;"
# Deve retornar: ok
```

> **Importante**: O backup deve ser feito com a aplicação **parada** para evitar corrupção. Se a aplicação não puder ser parada, use `sqlite3 backup` API ou snapshot do filesystem (LVM/ZFS).

---

## 5. Preparação da Variável de Ambiente

A nova Master Key deve ser passada via **variável de ambiente dedicada** (não a principal):

```bash
# Variável usada APENAS durante a migração
export FLOWENGINE_CREDENTIALS_MASTER_KEY_NEW="<nova-master-key-base64>"

# A variável principal NÃO deve ser alterada ainda
# FLOWENGINE_CREDENTIALS_MASTER_KEY permanece com o valor ANTIGO
```

> **Por que variável separada?** A migração é executada pelo provider **atual** (que tem a Master Key antiga). A nova Master Key é usada apenas para re-criptografar as KEKs. Após a migração, a aplicação é reiniciada com a nova Master Key na variável principal.

---

## 6. Execução da Migração (Apenas Offline / Administrativa)

> **Importante**: A migração da Master Key **não é exposta via API**. Isso evita qualquer risco de exposição da nova Master Key em logs, tracebacks, access logs, ou ferramentas de observabilidade. A migração deve ser executada como procedimento administrativo offline, diretamente no banco de dados, com a aplicação **parada**.

### Via Python (Script de Manutenção Offline)

```python
#!/usr/bin/env python3
import os
import sqlite3
import threading
from flowengine.integrations.credentials.sqlite_provider import SQLiteCredentialProvider

# Configuração
DB_PATH = "/path/to/flowengine.db"
NEW_MASTER_KEY = os.environ["FLOWENGINE_CREDENTIALS_MASTER_KEY_NEW"]
OLD_MASTER_KEY = os.environ["FLOWENGINE_CREDENTIALS_MASTER_KEY"]  # Atual

conn = sqlite3.connect(DB_PATH, check_same_thread=False)
conn.row_factory = sqlite3.Row
conn.execute("PRAGMA foreign_keys = ON")
lock = threading.RLock()

# Provider com Master Key ANTIGA (necessário para descriptografar KEKs existentes)
provider = SQLiteCredentialProvider(conn, lock, OLD_MASTER_KEY)

# Executa migração atômica
provider.migrate_master_key(NEW_MASTER_KEY)

# Verifica versão mais alta
row = conn.execute("SELECT MAX(key_id) FROM credential_keys").fetchone()
print(f"Migração concluída. Key version máxima: {row[0]}")

conn.close()
```

---

## 7. Verificação Pós-Migração (Antes da Reinicialização)

### 7.1 Verificar se credenciais antigas NÃO são legíveis com provider antigo

```python
# O provider ANTIGO (com master key antiga) deve FALHAR ao ler
try:
    provider.get(CredentialRef(namespace="prod", name="api-key"))
    print("FALHA: Provider antigo ainda lê credenciais!")
except DecryptionError:
    print("OK: Provider antigo não lê credenciais (esperado)")
```

### 7.2 Verificar se credenciais antigas SÃO legíveis com NOVA master key

```python
# Novo provider com Master Key NOVA
new_provider = SQLiteCredentialProvider(conn, lock, NEW_MASTER_KEY)
cred = new_provider.get(CredentialRef(namespace="prod", name="api-key"))
print(f"OK: Credencial lida com nova master key: {cred.value}")
```

### 7.3 Verificar estrutura do banco

```sql
-- Todas as key_versions devem ter rotated_at atualizado
SELECT key_id, is_active, rotated_at FROM credential_keys ORDER BY key_id;

-- Nenhuma credencial deve ter key_version = 0
SELECT COUNT(*) FROM credentials WHERE key_version = 0;
-- Deve retornar 0
```

---

## 8. Reinicialização da Aplicação

```bash
# 1. Atualize a variável de ambiente PRINCIPAL
export FLOWENGINE_CREDENTIALS_MASTER_KEY="<nova-master-key-base64>"

# 2. Remova a variável temporária (opcional, mas recomendado)
unset FLOWENGINE_CREDENTIALS_MASTER_KEY_NEW

# 3. Reinicie a aplicação
systemctl start flowengine  # ou docker start, etc.
```

### 8.1 Verificação Pós-Reinicialização

```bash
# Health check
curl http://localhost:8080/health

# Teste de leitura de credencial via API (se exposto) ou logs
# Verifique logs: "Credential provider initialized" sem erros
```

---

## 9. Recuperação em Caso de Falha

### 9.1 Falha ANTES do commit da transação (durante `migrate_master_key`)

A migração usa `BEGIN IMMEDIATE` + `rollback` em caso de exceção:

- **Estado**: Banco inalterado (rollback automático)
- **Ação**: Investigue o erro (logs), corrija, repita a migração
- **Backup**: Não necessário restaurar

```python
# Exemplo de erro tratado
try:
    provider.migrate_master_key(new_master_key)
except DecryptionError as e:
    print(f"Falha na migração: {e}")
    # Banco está inalterado - pode tentar novamente
```

### 9.2 Falha APÓS commit mas ANTES da reinicialização

- **Estado**: KEKs re-criptografadas com nova Master Key
- **Problema**: Aplicação rodando com Master Key antiga não consegue ler credenciais
- **Ação Imediata**: Pare a aplicação e restaure o backup

```bash
# Pare a aplicação
systemctl stop flowengine

# Restaure backup
cp /path/to/backups/flowengine.db.20261222-153000.bak /path/to/flowengine.db

# Reinicie com Master Key ANTIGA (variável não alterada)
systemctl start flowengine
```

> **Nota**: Se a aplicação já foi reiniciada com a nova Master Key, o rollback não é mais possível via backup simples (as KEKs no banco estão criptografadas com a nova key). Nesse caso, a recuperação requer a nova Master Key.

### 9.3 Falha APÓS reinicialização com nova Master Key

- **Estado**: Aplicação rodando com nova Master Key, banco migrado
- **Se houver problemas**: Verifique se a variável de ambiente está correta
- **Rollback completo**: Requer backup do banco **ANTES** da migração + Master Key antiga

```bash
# Cenário: Nova master key não funciona
# 1. Pare aplicação
systemctl stop flowengine

# 2. Restaure backup pré-migração
cp /path/to/backups/flowengine.db.20261222-153000.bak /path/to/flowengine.db

# 3. Garanta que variável de ambiente tem Master Key ANTIGA
export FLOWENGINE_CREDENTIALS_MASTER_KEY="<master-key-ANTIGA>"

# 4. Reinicie
systemctl start flowengine
```

---

## 10. Checklist de Validação

| Etapa | Verificação | ✓ |
|-------|-------------|---|
| Backup | `sqlite3 backup.db "PRAGMA integrity_check;"` retorna `ok` | ☐ |
| Nova Master Key | Gerada com entropia adequada, armazenada em vault | ☐ |
| Aplicação parada | Aplicação **parada** antes da migração | ☐ |
| Migração | Script Python `migrate_master_key()` executa sem erro | ☐ |
| Verificação antiga | Provider antigo falha ao ler (DecryptionError) | ☐ |
| Verificação nova | Novo provider lê credenciais antigas | ☐ |
| Reinicialização | Aplicação inicia sem erros de credenciais | ☐ |
| Pós-reinicialização | Health check OK, credenciais acessíveis | ☐ |

---

## 11. Referências de Código

| Função | Arquivo | Descrição |
|--------|---------|-----------|
| `migrate_master_key()` | `sqlite_provider.py` | Migração atômica de todas as KEKs |
| `rotate_kek()` | `sqlite_provider.py` | Rotação de KEK (mesma master key) |
| `rotate_key()` | `sqlite_provider.py` | Alias deprecated → `migrate_master_key()` |
| `_get_kek_by_version()` | `sqlite_provider.py` | Descriptografa KEK histórica com parâmetros do DB |
| API `/rotate-kek` | `api/__init__.py` | Endpoint admin para rotação KEK (mesma master key) |

> **Nota**: Não existe endpoint API para migração de Master Key. Use o script Python offline.

---

## 12. Notas de Segurança

1. **Nunca** armazene Master Keys no banco de dados, repositório Git, logs, ou arquivos de configuração versionados.
2. Use gerenciador de segredos (HashiCorp Vault, AWS Secrets Manager, Azure Key Vault, etc.) para armazenamento e rotação.
3. A migração de Master Key é **exclusivamente offline** — não há endpoint API. Isso elimina risco de exposição em access logs, tracebacks, ou ferramentas de observabilidade.
4. A variável `FLOWENGINE_CREDENTIALS_MASTER_KEY_NEW` (se usada no script) deve ser definida **apenas durante a migração** e removida imediatamente após.
5. Monitore logs para tentativas de acesso com Master Key incorreta (geram `DecryptionError`).
6. Teste o procedimento em ambiente de staging **antes** de aplicar em produção.

---

## 13. Teste Automatizado de Referência

O teste `test_migrate_master_key` em `tests/test_credentials.py` valida o fluxo completo:

```python
def test_migrate_master_key(self, provider, db_connection, db_lock):
    # 1. Cria credencial com master key antiga
    provider.create(ref, "bearer", {"token": "secret-v1"})
    cred_before = provider.get(ref)
    assert cred_before.value == {"token": "secret-v1"}

    # 2. Migra para nova master key
    provider.migrate_master_key("new-master-key-32-bytes-long!!")

    # 3. Provider antigo NÃO lê mais
    try:
        provider.get(ref)
        assert False
    except DecryptionError:
        pass

    # 4. Novo provider lê TUDO
    new_provider = SQLiteCredentialProvider(db_connection, db_lock, "new-master-key...")
    cred_after = new_provider.get(ref)
    assert cred_after.value == {"token": "secret-v1"}

    # 5. Novas credenciais funcionam
    new_provider.create(ref2, "bearer", {"token": "secret-v2"})
```