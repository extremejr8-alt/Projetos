from aether_host.validators import validate_windows_path

# Test with actual string that would come from user input
# User types: r"\\.\pipe\test" -> this is '\\\\.\\pipe\\test' in memory
test_input = r"\\.\pipe\test"
print("test_input:", repr(test_input))
check = "\\\\.\\"
print("check:", repr(check))
print("startswith:", test_input.startswith(check))

# Test with the expanded path
from aether_host.validators import expand_percent_vars_only
expanded = expand_percent_vars_only(test_input)
print("expanded:", repr(expanded))
print("expanded.startswith:", expanded.startswith(check))

# Now test validate_windows_path
try:
    validate_windows_path(test_input, "executable")
    print("No error")
except Exception as e:
    print(f"Error: {e}")