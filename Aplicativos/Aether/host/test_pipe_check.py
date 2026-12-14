import sys
sys.path.insert(0, '.')
import aether_host.ipc_server
importlib.reload(aether_host.ipc_server)
import uuid
pipe_name = r"\\.\pipe\aether-test-" + uuid.uuid4().hex[:10]
print('pipe_name:', repr(pipe_name))
prefix = "\\\\.\\pipe\\"
print('prefix:', repr(prefix))
print('starts with:', pipe_name.startswith(prefix))