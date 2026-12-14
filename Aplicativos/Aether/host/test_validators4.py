# Test the actual device namespace prefix check
raw = r"\\.\pipe\test"
print("raw:", repr(raw))

# What the code checks
check = "\\\\.\\"
print("check:", repr(check))
print("raw.startswith(check):", raw.startswith(check))

# The raw_path in the validator gets the raw string
# When user passes r"\\.\pipe\test" the string is '\\\\.\\pipe\\test'
test_input = r"\\.\pipe\test"
print("test_input:", repr(test_input))
print("test_input.startswith('\\\\.\\'):", test_input.startswith("\\\\.\\"))