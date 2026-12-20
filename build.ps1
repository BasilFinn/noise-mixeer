$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    $python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $python)) { throw 'Run uv venv first.' }
    if ((Test-Path -LiteralPath 'dist\PicoMixer.exe') -and
        (Get-Process -Name PicoMixer -ErrorAction SilentlyContinue)) {
        throw 'Quit Pico Mixer before rebuilding.'
    }
    New-Item -ItemType Directory -Path build -Force | Out-Null
    Push-Location -LiteralPath 'windows'
    try {
        & $python -c "from mixer_tray import tray_image; tray_image().save('../build/PicoMixer.ico', sizes=[(n,n) for n in (16,24,32,48,64,128)])"
        if ($LASTEXITCODE) { throw 'Icon generation failed.' }
    } finally {
        Pop-Location
    }
    & $python -m PyInstaller --noconfirm --onefile --windowed --name PicoMixer --specpath build --icon "$PSScriptRoot\build\PicoMixer.ico" --hidden-import pystray._win32 --exclude-module tkinter --log-level WARN windows\mixer_tray.py
    if ($LASTEXITCODE) { throw 'Packaging failed.' }
    Get-FileHash -Algorithm SHA256 -LiteralPath dist\PicoMixer.exe | Format-List
} finally {
    Pop-Location
}
