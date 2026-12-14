import sys
sys.path.insert(0, '.')
import uuid
pipe_name = r"\\.\pipe\aether-test-" + uuid.uuid4().hex[:10]
print(repr(pipe_name))
print(pipe_name.startswith(r"\\.\pipe\"))