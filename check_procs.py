import subprocess

out = subprocess.check_output(
    ["powershell", "-NoProfile", "-Command",
     "Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'cmd.exe' } | Select-Object ProcessId,Name,CommandLine | ConvertTo-Json -Compress"],
    text=True,
)
print(out)