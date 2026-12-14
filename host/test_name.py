# Exact check from ipc_server.py line 426
code_prefix = "\\\\.\\pipe\\"
print("Code prefix repr:", repr(code_prefix))
print("Code prefix:", code_prefix)
print("Code prefix len:", len(code_prefix))
for i, c in enumerate(code_prefix):
    print(f"  [{i}] = {repr(c)} (ord={ord(c)})")

# Test string as used in test
test_s = r'\\.\pipe\aether-test-123'
print("\nTest string repr:", repr(test_s))
print("Test string:", test_s)
print("Test string len:", len(test_s))
for i, c in enumerate(test_s[:12]):
    print(f"  [{i}] = {repr(c)} (ord={ord(c)})")

print("\nStartswith:", test_s.startswith(code_prefix))

# What Windows actually expects
# Windows named pipe: \\.\pipe\name
# As Python raw string: r'\\.\pipe\name'
# As Python regular string: '\\\\.\\\\pipe\\\\name'
win_prefix_raw = r'\\.\pipe'
print("\nWindows prefix (raw) repr:", repr(win_prefix_raw))
print("Windows prefix (raw):", win_prefix_raw)
for i, c in enumerate(win_prefix_raw):
    print(f"  [{i}] = {repr(c)} (ord={ord(c)})")

win_prefix_reg = '\\\\.\\\\pipe\\\\'
print("\nWindows prefix (regular) repr:", repr(win_prefix_reg))
print("Windows prefix (regular):", win_prefix_reg)
for i, c in enumerate(win_prefix_reg):
    print(f"  [{i}] = {repr(c)} (ord={ord(c)})")

print("\nTest startswith win_prefix_raw:", test_s.startswith(win_prefix_raw))
print("Test startswith win_prefix_reg:", test_s.startswith(win_prefix_reg))