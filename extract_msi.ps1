$msiPath = 'C:\Users\Luiggi\Desktop\ㅤㅤ\Aplicativos\Meu Sermão\meusermao-1.0.0.msi'
$targetDir = 'C:\temp\msi_extract3'
if (-not (Test-Path $targetDir)) { New-Item -ItemType Directory -Path $targetDir }
$args = @('/a', $msiPath, '/qn', "TARGETDIR=$targetDir")
Start-Process msiexec.exe -ArgumentList $args -Wait -NoNewWindow
Write-Host 'Done'