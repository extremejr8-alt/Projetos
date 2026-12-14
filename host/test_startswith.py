s = r'\\.\pipe\aether-test-123'
print('s:', repr(s))
print('s[:9]:', repr(s[:9]))
prefix = r'\\.\pipe\\'
print('prefix:', repr(prefix))
print('match:', s[:9] == prefix)