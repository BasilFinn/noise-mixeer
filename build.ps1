param(
    [ValidatePattern('^[0-9]+\.[0-9]+\.[0-9]+$')]
    [string]$Version = '0.0.0'
)

$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    $python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $python)) { throw 'Run uv venv first.' }
    if ((Test-Path -LiteralPath 'dist\NoiseMixeer.exe') -and
        (Get-Process -Name NoiseMixeer -ErrorAction SilentlyContinue)) {
        throw 'Quit Noise Mixeer before rebuilding.'
    }
    $expected = (Get-Content -LiteralPath .python-version -Raw).Trim()
    $actual = & $python -c "import platform; print(platform.python_version())"
    if ($LASTEXITCODE -or $actual -ne $expected) { throw "Recreate .venv with Python $expected." }
    & uv pip install --check --python $python --require-hashes --only-binary :all: -r requirements-build.txt
    if ($LASTEXITCODE) { throw 'Check the build dependencies. See README.md.' }
    & $python -m unittest -q
    if ($LASTEXITCODE) { throw 'Tests failed.' }

    New-Item -ItemType Directory -Path build -Force | Out-Null
    Push-Location -LiteralPath 'windows'
    try {
        & $python -c "from mixer_tray import tray_image; tray_image().save('../build/NoiseMixeer.ico', sizes=[(n,n) for n in (16,24,32,48,64,128)])"
        if ($LASTEXITCODE) { throw 'Icon generation failed.' }
    } finally {
        Pop-Location
    }
    # Windows Explorer and Task Manager read these fields from the executable.
    $parts = ([version]$Version).ToString(3).Replace('.', ', ') + ', 0'
    @"
VSVersionInfo(
    ffi=FixedFileInfo(filevers=($parts), prodvers=($parts), fileType=1),
    kids=[
        StringFileInfo([StringTable('040904B0', [
            StringStruct('FileDescription', 'Noise Mixeer'),
            StringStruct('ProductName', 'Noise Mixeer'),
            StringStruct('InternalName', 'NoiseMixeer'),
            StringStruct('OriginalFilename', 'NoiseMixeer.exe'),
            StringStruct('FileVersion', '$Version'),
            StringStruct('ProductVersion', '$Version')
        ])]),
        VarFileInfo([VarStruct('Translation', [1033, 1200])])
    ]
)
"@ | Set-Content -LiteralPath build\version.txt -Encoding Ascii
    $options = @(
        '--noconfirm', '--onefile', '--windowed', '--name', 'NoiseMixeer',
        '--specpath', 'build', '--icon', "$PSScriptRoot\build\NoiseMixeer.ico",
        '--version-file', "$PSScriptRoot\build\version.txt",
        '--hidden-import', 'pystray._win32', '--exclude-module', 'tkinter',
        '--log-level', 'WARN', 'windows\mixer_tray.py'
    )
    & $python -m PyInstaller @options
    if ($LASTEXITCODE) { throw 'Packaging failed.' }
    Get-FileHash -Algorithm SHA256 -LiteralPath dist\NoiseMixeer.exe | Format-List
} finally {
    Pop-Location
}
