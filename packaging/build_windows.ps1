# Gera o executável do Windows (pasta + zip) com flet pack (PyInstaller).
# Uso, na raiz do projeto:   powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1
# Gera também o instalador (Inno Setup 6, packaging\dlprip.iss); -SemInstalador pula essa etapa.
param([switch]$SemInstalador)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$version = (Select-String -Path pyproject.toml -Pattern '^version = "(.+)"').Matches[0].Groups[1].Value
# SemVer (MAJOR.MINOR.PATCH[-pré-release]); o Windows só aceita 4 números na versão do arquivo
$semver = [regex]::Match($version, '^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(-[0-9A-Za-z-]+(\.[0-9A-Za-z-]+)*)?$')
if (-not $semver.Success) { throw "versão '$version' do pyproject.toml não segue SemVer" }
$fileVersion = "$($semver.Groups[1].Value).$($semver.Groups[2].Value).$($semver.Groups[3].Value).0"
$name = "DLPRIP"
$dist = Join-Path $root "dist"
Write-Host "Versão $version"

# terminais abertos antes de instalar o uv herdam um PATH antigo: relê o PATH do registro
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    $env:Path = @(
        [Environment]::GetEnvironmentVariable("Path", "User"),
        [Environment]::GetEnvironmentVariable("Path", "Machine"),
        $env:Path
    ) -join ";"
}
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    throw "uv não encontrado. Instale-o (veja o README) e abra um terminal novo."
}

uv sync --group dev
# FFmpeg/ffprobe (LGPL) e Deno vão junto do executável: o usuário não instala nada
uv run python scripts\baixar_ferramentas.py
if ($LASTEXITCODE -ne 0) { throw "preparação das ferramentas falhou" }
uv run pytest -q
if ($LASTEXITCODE -ne 0) { throw "testes unitários falharam" }

Remove-Item -Recurse -Force (Join-Path $dist $name) -ErrorAction SilentlyContinue
uv run flet pack packaging\launch.py `
    --name $name `
    --product-name $name `
    --product-version $version `
    --file-version $fileVersion `
    --file-description "Obtém o áudio de conteúdos autorizados" `
    --copyright "Copyright (c) 2026 Salustiano Muniz. Licença MIT." `
    --icon src\dlprip\assets\icon.ico `
    --add-data "src\dlprip\assets;dlprip\assets" `
    --distpath $dist `
    -D -y `
    -- --collect-data yt_dlp_ejs --collect-submodules yt_dlp_ejs --exclude-module mutagen `
       --copy-metadata yt-dlp --copy-metadata yt-dlp-ejs --copy-metadata flet `
       --copy-metadata flet-video --copy-metadata dlprip
if ($LASTEXITCODE -ne 0) { throw "flet pack falhou" }

Copy-Item -Recurse (Join-Path $root "vendor\tools") (Join-Path $dist "$name\tools")
# “Sobre → Abrir licenças incluídas no app” abre esta pasta; LICENSE também fica na raiz do pacote
Copy-Item (Join-Path $root "LICENSE") (Join-Path $dist "$name\LICENSE.txt")
Copy-Item (Join-Path $root "LICENSE") (Join-Path $dist "$name\tools\licencas\DLPRIP-MIT.txt")
Copy-Item (Join-Path $root "docs\LICENCAS_TERCEIROS.md") (Join-Path $dist "$name\tools\licencas")

# autoteste com um PATH mínimo, como numa máquina sem FFmpeg nem runtime JS instalados
$exe = Join-Path $dist "$name\$name.exe"
$report = Join-Path $dist "autoteste.txt"
$savedPath = $env:Path
try {
    $env:Path = "$env:SystemRoot\System32;$env:SystemRoot;$env:SystemRoot\System32\WindowsPowerShell\v1.0"
    & $exe --self-test --report $report | Out-Null
} finally {
    $env:Path = $savedPath
}
Get-Content $report -Encoding UTF8
if (-not (Select-String -Path $report -Pattern "AUTOTESTE OK" -Quiet -Encoding UTF8)) { throw "autoteste do executável falhou" }

# o antivírus pode manter arquivos recém-gerados abertos por alguns segundos
$zip = Join-Path $dist ("DLPRIP-$version-windows-x64.zip")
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

if ($SemInstalador) { return }

# instalador: ISCC.exe do Inno Setup 6 (variável ISCC, PATH ou pastas padrão da instalação)
$iscc = @(
    $env:ISCC,
    (Get-Command ISCC.exe -ErrorAction SilentlyContinue).Source,
    (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe"),
    (Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe"),
    (Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe")
) | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
if (-not $iscc) {
    throw ("Inno Setup 6 não encontrado. Instale com: winget install --id JRSoftware.InnoSetup -e " +
           "--scope user (ou rode com -SemInstalador para gerar só o zip).")
}
& $iscc /Q "/DAppVersion=$version" "/DFileVersion=$fileVersion" "/DSourceDir=$(Join-Path $dist $name)" `
    "/DOutputDir=$dist" (Join-Path $root "packaging\dlprip.iss")
if ($LASTEXITCODE -ne 0) { throw "Inno Setup falhou" }
$setup = Join-Path $dist ("$name-$version-windows-x64-setup.exe")
Write-Host ("Instalador: {0} ({1:N1} MB)" -f $setup, ((Get-Item $setup).Length / 1MB))
