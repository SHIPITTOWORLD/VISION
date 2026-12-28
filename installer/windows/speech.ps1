$ErrorActionPreference = 'Stop'
$dir = Join-Path (Get-Location) 'payload'
New-Item -ItemType Directory -Force $dir, out | Out-Null
$name = 'vosk-model-small-en-us-0.15'
$hash = '30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498'
$zip = "out/$name.zip"
if (!(Test-Path $zip)) {
    curl.exe --fail --location --retry 3 --max-time 150 "https://alphacephei.com/vosk/models/$name.zip" -o $zip
    if ($LASTEXITCODE) { throw 'Speech model download failed' }
}
if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne $hash) { throw 'Speech model failed verification' }
Expand-Archive -Path $zip -DestinationPath $dir -Force
if (!(Test-Path "$dir/$name/am/final.mdl")) { throw 'Missing offline model' }
