# Gera o executável do Windows (pasta + zip) com flet pack (PyInstaller).
# Uso, na raiz do projeto:   powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$version = (Select-String -Path pyproject.toml -Pattern '^version = "(.+)"').Matches[0].Groups[1].Value
$name = "YouTube Audio Downloader"
$dist = Join-Path $root "dist"
Write-Host "Versão $version"

uv sync --group dev
uv run pytest -q
if ($LASTEXITCODE -ne 0) { throw "testes unitários falharam" }

Remove-Item -Recurse -Force (Join-Path $dist $name) -ErrorAction SilentlyContinue
uv run flet pack packaging\launch.py `
    --name $name `
    --product-name $name `
    --product-version $version `
    --file-version "1.0.0.0" `
    --file-description "Obtém o áudio de conteúdos autorizados" `
    --copyright "Uso sujeito aos termos das plataformas e dos titulares" `
    --distpath $dist `
    -D -y `
    -- --collect-data yt_dlp_ejs --collect-submodules yt_dlp_ejs --exclude-module mutagen `
       --copy-metadata yt-dlp --copy-metadata yt-dlp-ejs --copy-metadata flet `
       --copy-metadata flet-video --copy-metadata youtube-audio-downloader
if ($LASTEXITCODE -ne 0) { throw "flet pack falhou" }

$exe = Join-Path $dist "$name\$name.exe"
$report = Join-Path $dist "autoteste.txt"
& $exe --self-test --report $report | Out-Null
Get-Content $report -Encoding UTF8
if (-not (Select-String -Path $report -Pattern "AUTOTESTE OK" -Quiet -Encoding UTF8)) { throw "autoteste do executável falhou" }

# o antivírus pode manter arquivos recém-gerados abertos por alguns segundos
$zip = Join-Path $dist ("YouTubeAudioDownloader-$version-windows-x64.zip")
for ($try = 1; $try -le 5; $try++) {
    try {
        Remove-Item $zip -ErrorAction SilentlyContinue
        Compress-Archive -Path (Join-Path $dist $name) -DestinationPath $zip -ErrorAction Stop
        break
    } catch {
        if ($try -eq 5) { throw }
        Write-Host "Arquivo em uso; nova tentativa em 5 s ($try/5)"
        Start-Sleep -Seconds 5
    }
}
Write-Host ("Pacote: {0} ({1:N1} MB)" -f $zip, ((Get-Item $zip).Length / 1MB))
