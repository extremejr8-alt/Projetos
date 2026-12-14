import sys
sys.path.insert(0, '.')
import aether_host.ipc_server
importlib.reload(aether_host.ipc_server)
print('Validation string:', repr('\\\\.\\pipe\\'))
expected = r'\\.\pipe\'
print('Expected:', repr(expected))