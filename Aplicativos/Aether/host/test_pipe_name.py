import uuid
# Correct way
s1 = r'\\.\pipe\aether-test-' + uuid.uuid4().hex[:10]
print('r string + concat:', repr(s1))
print('startswith check:', s1.startswith(r'\\.\pipe\\'))