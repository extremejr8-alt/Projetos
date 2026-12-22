#!/usr/bin/env python3
"""
Teste de integração real de migração de Master Key com reinicialização de processo.

Este teste valida o fluxo completo:
1. Processo 1: Cria credenciais com Master Key antiga
2. Processo 1: Encerra
3. Script de migração: Executa migrate_master_key() offline
4. Processo 2: Inicia com nova Master Key
5. Processo 2: Lê credenciais antigas
6. Processo 2: Cria e lê nova credencial
7. Verifica: Master Key antiga NÃO descriptografa após migração
"""

import os
import sys
import sqlite3
import tempfile
import subprocess
import threading

# Ensure test mode for reduced Scrypt params
os.environ["FLOWENGINE_ENV"] = "test"
os.environ["FLOWENGINE_CREDENTIALS_TEST_MODE"] = "1"
os.environ["FLOWENGINE_SCRYPT_N"] = "16384"
os.environ["FLOWENGINE_SCRYPT_R"] = "8"
os.environ["FLOWENGINE_SCRYPT_P"] = "1"

OLD_MASTER_KEY = "old-master-key-32-bytes-long!!"
NEW_MASTER_KEY = "new-master-key-32-bytes-long!!"


PROCESS1_SCRIPT = """
import os
import sqlite3
import threading
os.environ["FLOWENGINE_ENV"] = "test"
os.environ["FLOWENGINE_CREDENTIALS_TEST_MODE"] = "1"
os.environ["FLOWENGINE_SCRYPT_N"] = "16384"
os.environ["FLOWENGINE_SCRYPT_R"] = "8"
os.environ["FLOWENGINE_SCRYPT_P"] = "1"

from flowengine.integrations.credentials.sqlite_provider import SQLiteCredentialProvider
from flowengine.integrations.credentials.provider import CredentialRef

DB_PATH = "__DB_PATH__"
OLD_MASTER_KEY = "__OLD_MASTER_KEY__"

conn = sqlite3.connect(DB_PATH, check_same_thread=False)
conn.row_factory = sqlite3.Row
conn.execute("PRAGMA foreign_keys = ON")
lock = threading.RLock()

provider = SQLiteCredentialProvider(conn, lock, OLD_MASTER_KEY)

# Create credentials
ref1 = CredentialRef(namespace="prod", name="api-key")
provider.create(ref1, "bearer", {"token": "secret-api-key-v1"})

ref2 = CredentialRef(namespace="prod", name="db-password")
provider.create(ref2, "password", {"username": "admin", "password": "super-secret-v1"})

# Verify they're readable
cred1 = provider.get(ref1)
cred2 = provider.get(ref2)
assert cred1.value == {"token": "secret-api-key-v1"}, "cred1 mismatch"
assert cred2.value == {"username": "admin", "password": "super-secret-v1"}, "cred2 mismatch"

print("PROCESS1: Credentials created and verified")
print("PROCESS1: Key versions in DB:")
rows = conn.execute("SELECT key_id, is_active FROM credential_keys ORDER BY key_id").fetchall()
for row in rows:
    print("  key_id={}, is_active={}".format(row["key_id"], row["is_active"]))

cred_rows = conn.execute("SELECT name, key_version FROM credentials").fetchall()
for row in cred_rows:
    print("  credential={}, key_version={}".format(row["name"], row["key_version"]))

conn.close()
print("PROCESS1: SUCCESS")
"""


MIGRATION_SCRIPT = """
import os
import sqlite3
import threading
os.environ["FLOWENGINE_ENV"] = "test"
os.environ["FLOWENGINE_CREDENTIALS_TEST_MODE"] = "1"
os.environ["FLOWENGINE_SCRYPT_N"] = "16384"
os.environ["FLOWENGINE_SCRYPT_R"] = "8"
os.environ["FLOWENGINE_SCRYPT_P"] = "1"

from flowengine.integrations.credentials.sqlite_provider import SQLiteCredentialProvider

DB_PATH = "__DB_PATH__"
OLD_MASTER_KEY = "__OLD_MASTER_KEY__"
NEW_MASTER_KEY = "__NEW_MASTER_KEY__"

conn = sqlite3.connect(DB_PATH, check_same_thread=False)
conn.row_factory = sqlite3.Row
conn.execute("PRAGMA foreign_keys = ON")
lock = threading.RLock()

# Provider com Master Key ANTIGA (necessário para descriptografar KEKs existentes)
provider = SQLiteCredentialProvider(conn, lock, OLD_MASTER_KEY)

print("MIGRATION: Starting master key migration...")
provider.migrate_master_key(NEW_MASTER_KEY)
print("MIGRATION: Migration completed")

# Verify key versions
rows = conn.execute("SELECT key_id, is_active, rotated_at FROM credential_keys ORDER BY key_id").fetchall()
print("MIGRATION: Key versions after migration:")
for row in rows:
    print("  key_id={}, is_active={}, rotated_at={}".format(row["key_id"], row["is_active"], row["rotated_at"]))

# Verify old provider CANNOT read anymore
from flowengine.integrations.credentials.provider import CredentialRef, DecryptionError
try:
    cred = provider.get(CredentialRef(namespace="prod", name="api-key"))
    print("MIGRATION: ERROR - Old provider still reads!")
    import sys
    sys.exit(1)
except DecryptionError:
    print("MIGRATION: OK - Old provider correctly fails to read")

conn.close()
print("MIGRATION: SUCCESS")
"""


PROCESS2_SCRIPT = """
import os
import sqlite3
import threading
os.environ["FLOWENGINE_ENV"] = "test"
os.environ["FLOWENGINE_CREDENTIALS_TEST_MODE"] = "1"
os.environ["FLOWENGINE_SCRYPT_N"] = "16384"
os.environ["FLOWENGINE_SCRYPT_R"] = "8"
os.environ["FLOWENGINE_SCRYPT_P"] = "1"

from flowengine.integrations.credentials.sqlite_provider import SQLiteCredentialProvider
from flowengine.integrations.credentials.provider import CredentialRef

DB_PATH = "__DB_PATH__"
NEW_MASTER_KEY = "__NEW_MASTER_KEY__"

conn = sqlite3.connect(DB_PATH, check_same_thread=False)
conn.row_factory = sqlite3.Row
conn.execute("PRAGMA foreign_keys = ON")
lock = threading.RLock()

# Novo provider com Master Key NOVA (simula reinicialização da aplicação)
provider = SQLiteCredentialProvider(conn, lock, NEW_MASTER_KEY)

print("PROCESS2: New provider initialized with NEW master key")

# 1. Ler credenciais antigas
cred1 = provider.get(CredentialRef(namespace="prod", name="api-key"))
assert cred1.value == {"token": "secret-api-key-v1"}, "cred1 mismatch"
print("PROCESS2: Old credential 'api-key' read successfully")

cred2 = provider.get(CredentialRef(namespace="prod", name="db-password"))
assert cred2.value == {"username": "admin", "password": "super-secret-v1"}, "cred2 mismatch"
print("PROCESS2: Old credential 'db-password' read successfully")

# 2. Criar nova credencial
ref3 = CredentialRef(namespace="prod", name="new-service-token")
provider.create(ref3, "bearer", {"token": "new-service-token-v2"})
cred3 = provider.get(ref3)
assert cred3.value == {"token": "new-service-token-v2"}, "cred3 mismatch"
print("PROCESS2: New credential 'new-service-token' created and read")

# 3. Verificar key versions
cred_rows = conn.execute("SELECT name, key_version FROM credentials").fetchall()
print("PROCESS2: Credential key_versions:")
for row in cred_rows:
    print("  credential={}, key_version={}".format(row["name"], row["key_version"]))

key_rows = conn.execute("SELECT key_id, is_active FROM credential_keys ORDER BY key_id").fetchall()
print("PROCESS2: Key versions:")
for row in key_rows:
    print("  key_id={}, is_active={}".format(row["key_id"], row["is_active"]))

conn.close()
print("PROCESS2: SUCCESS")
"""


VERIFY_OLD_KEY_SCRIPT = """
import os
import sqlite3
import threading
os.environ["FLOWENGINE_ENV"] = "test"
os.environ["FLOWENGINE_CREDENTIALS_TEST_MODE"] = "1"
os.environ["FLOWENGINE_SCRYPT_N"] = "16384"
os.environ["FLOWENGINE_SCRYPT_R"] = "8"
os.environ["FLOWENGINE_SCRYPT_P"] = "1"

from flowengine.integrations.credentials.sqlite_provider import SQLiteCredentialProvider
from flowengine.integrations.credentials.provider import CredentialRef, DecryptionError

DB_PATH = "__DB_PATH__"
OLD_MASTER_KEY = "__OLD_MASTER_KEY__"
NEW_MASTER_KEY = "__NEW_MASTER_KEY__"

conn = sqlite3.connect(DB_PATH, check_same_thread=False)
conn.row_factory = sqlite3.Row
conn.execute("PRAGMA foreign_keys = ON")
lock = threading.RLock()

# Provider com Master Key ANTIGA - deve falhar NA INICIALIZACAO
# (o construtor valida se consegue descriptografar a KEK ativa)
try:
    provider = SQLiteCredentialProvider(conn, lock, OLD_MASTER_KEY)
    print("VERIFY_OLD_KEY: FAIL - Old master key provider initialized successfully!")
    import sys
    sys.exit(1)
except DecryptionError:
    print("VERIFY_OLD_KEY: OK - Old master key correctly fails at provider initialization")

# Also test new master key still works
provider_new = SQLiteCredentialProvider(conn, lock, NEW_MASTER_KEY)
cred = provider_new.get(CredentialRef(namespace="prod", name="api-key"))
assert cred.value == {"token": "secret-api-key-v1"}, "new key mismatch"
print("VERIFY_OLD_KEY: OK - New master key still works")

conn.close()
print("VERIFY_OLD_KEY: SUCCESS")
"""


def run_script(script_template: str, replacements: dict, step_name: str) -> None:
    """Run a script template with replacements."""
    script = script_template
    for key, value in replacements.items():
        script = script.replace(key, value)

    result = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if result.returncode != 0:
        print(f"{step_name} FAILED (exit code {result.returncode}):")
        print(f"STDOUT:\n{result.stdout}")
        print(f"STDERR:\n{result.stderr}")
        raise RuntimeError(f"{step_name} failed")
    print(result.stdout)


def apply_migrations(db_path: str):
    """Apply database migrations."""
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    from flowengine.storage.migrations import apply
    apply(conn)
    conn.close()


def main():
    print("=" * 60)
    print("TESTE DE INTEGRACAO: Migracao Master Key + Reinicializacao Real")
    print("=" * 60)

    # Create temporary database
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name

    replacements = {
        "__DB_PATH__": db_path,
        "__OLD_MASTER_KEY__": OLD_MASTER_KEY,
        "__NEW_MASTER_KEY__": NEW_MASTER_KEY,
    }

    try:
        print(f"\n[1/5] Aplicando migracoes em {db_path}...")
        apply_migrations(db_path)

        print("\n[2/5] Processo 1: Criando credenciais com Master Key ANTIGA...")
        run_script(PROCESS1_SCRIPT, replacements, "PROCESS1")

        print("\n[3/5] Migracao OFFLINE: Executando migrate_master_key() com app parado...")
        run_script(MIGRATION_SCRIPT, replacements, "MIGRATION")

        print("\n[4/5] Processo 2: Nova instancia com Master Key NOVA (simula restart)...")
        run_script(PROCESS2_SCRIPT, replacements, "PROCESS2")

        print("\n[5/5] Verificacao: Master Key antiga NAO descriptografa apos migracao...")
        run_script(VERIFY_OLD_KEY_SCRIPT, replacements, "VERIFY_OLD_KEY")

        print("\n" + "=" * 60)
        print("TODOS OS TESTES DE INTEGRACAO PASSARAM!")
        print("=" * 60)

    finally:
        # Cleanup
        try:
            os.unlink(db_path)
        except OSError:
            pass


if __name__ == "__main__":
    main()