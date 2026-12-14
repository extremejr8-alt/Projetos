from aether_host.validators import validate_windows_path

# Test extended-length
test1 = r"\\?\C:\path"
print("test1:", repr(test1))
try:
    validate_windows_path(test1, "executable")
    print("No error")
except Exception as e:
    print(f"Error: {e}")

# Test UNC
test2 = r"\\server\share\path"
print("\ntest2:", repr(test2))
try:
    validate_windows_path(test2, "executable")
    print("No error")
except Exception as e:
    print(f"Error: {e}")

# Test relative path
test3 = r"..\path"
print("\ntest3:", repr(test3))
try:
    validate_windows_path(test3, "executable")
    print("No error")
except Exception as e:
    print(f"Error: {e}")

# Test console alias
test4 = r"C:\CONIN$"
print("\ntest4:", repr(test4))
try:
    validate_windows_path(test4, "executable")
    print("No error")
except Exception as e:
    print(f"Error: {e}")

# Test control char
test5 = "C:\\path\\" + chr(0)
print("\ntest5:", repr(test5))
try:
    validate_windows_path(test5, "executable")
    print("No error")
except Exception as e:
    print(f"Error: {e}")