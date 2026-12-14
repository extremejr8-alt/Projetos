from aether_host.validators import _split_windows_path

raw = r'\\.\pipe\test'
segments = _split_windows_path(raw)
print('segments:', segments)

for seg in segments:
    print(f'  segment: {repr(seg)}, ends with dot: {seg.endswith(".")}, ends with space: {seg.endswith(" ")}')