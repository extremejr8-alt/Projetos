import sys
sys.path.insert(0, '.')
import uuid
pipe_name = r"\\.\pipe\aether-test-" + uuid.uuid4().hex[:10]
print('pipe_name:', repr(pipe_name))
prefix = r"\\.\pipe\"
print('prefix:', repr(prefix))
print('starts with:', pipe_name.startswith(prefix))