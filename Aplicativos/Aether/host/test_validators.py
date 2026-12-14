from aether_host.validators import _has_invalid_chars

# Test with actual control character
test_str = 'C:\\path\\' + chr(0)
print('Has invalid NUL:', _has_invalid_chars(test_str))
print('Repr:', repr(test_str))

# Test with tab
test_str2 = 'C:\\path\\' + chr(9)
print('Has invalid tab:', _has_invalid_chars(test_str2))

# Test with backslash-x00 string literal
test_str3 = r'C:\path\x00'
print('Has invalid literal x00:', _has_invalid_chars(test_str3))
print('Repr:', repr(test_str3))