from aether_host.validators import _has_ads, _has_invalid_chars, _has_trailing_space_or_dot, _is_absolute_local_drive_path

raw = r'\\.\pipe\test'
print('raw:', repr(raw))
print('startswith:', raw.startswith('\\\\.\\'))

# Test ADS detection
print('_has_ads:', _has_ads(raw))

# Test invalid chars
print('_has_invalid_chars:', _has_invalid_chars(raw))

# Test trailing space/dot
print('_has_trailing_space_or_dot:', _has_trailing_space_or_dot(raw))

# Test absolute local drive path
print('_is_absolute_local_drive_path:', _is_absolute_local_drive_path(raw))

# Test expand_percent_vars_only
from aether_host.validators import expand_percent_vars_only
try:
    result = expand_percent_vars_only(raw)
    print('expanded:', repr(result))
except Exception as e:
    print('expand error:', e)