#Requires -Version 7.0
[CmdletBinding()]
param(
    [string] $OutDir = (Join-Path (Get-Location) 'dist-windows'),
    [string] $ExpectedVersion = '',
    [switch] $SmokeInstall
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
# Check native exit codes explicitly, including installer and uninstaller.
$PSNativeCommandUseErrorActionPreference = $false

if (-not $IsWindows -or [System.Runtime.InteropServices.RuntimeInformation]::OSArchitecture -ne 'X64') {
    throw 'Build on x64 Windows with MSVC, Rustup, and Inno Setup 6.'
}
if ($SmokeInstall -and $env:GITHUB_ACTIONS -ne 'true') {
    throw '-SmokeInstall is reserved for the disposable GitHub Actions runner.'
}

$Target = 'x86_64-pc-windows-msvc'
$Toolchain = "1.96.0-$Target"
$Project = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$Manifest = Join-Path $Project 'Cargo.toml'
$OutDir = [IO.Path]::GetFullPath($OutDir)
$TempRoot = if ($env:RUNNER_TEMP) { $env:RUNNER_TEMP } else { [IO.Path]::GetTempPath() }
$Stage = Join-Path $TempRoot ('aor-win-' + [Guid]::NewGuid().ToString('N').Substring(0, 12))
$VcProgramFiles = [Environment]::GetEnvironmentVariable('ProgramFiles(x86)')

function Invoke-Native {
    param([string] $Program, [string[]] $ArgumentList)
    & $Program @ArgumentList
    if ($LASTEXITCODE -ne 0) {
        throw "$Program exited with code $LASTEXITCODE"
    }
}

function Find-InnoSetup {
    $knownPath = Join-Path $VcProgramFiles 'Inno Setup 6\ISCC.exe'
    if (Test-Path -LiteralPath $knownPath -PathType Leaf) { return $knownPath }
    $Compiler = Get-Command ISCC.exe -CommandType Application -All -ErrorAction Stop |
        Select-Object -First 1
    return $Compiler.Path
}

function Find-CPython {
    # GitHub Windows images can have both hosted CPython and an app-execution
    # alias. Get-Command -All deliberately returns a list, not one runnable path.
    $Applications = Get-Command python.exe -CommandType Application -All -ErrorAction SilentlyContinue
    foreach ($Application in $Applications) {
        $Path = $Application.Path
        if (
            -not $Path -or
            $Path -match '(^|[\\/])WindowsApps([\\/]|$)' -or
            -not (Test-Path -LiteralPath $Path -PathType Leaf -ErrorAction SilentlyContinue)
        ) { continue }
        try {
            $Implementation = @(Invoke-Native $Path @(
                '-I', '-c', 'import sys; print(sys.implementation.name)'
            ) 2>$null)
        }
        catch { continue }
        if ($Implementation.Count -eq 1 -and $Implementation[0] -ceq 'cpython') {
            return $Path
        }
    }
    throw 'CPython (python.exe) was not found on PATH outside WindowsApps. Install CPython for the installer smoke tests.'
}

function Find-Dumpbin {
    $VsWhere = Join-Path $VcProgramFiles 'Microsoft Visual Studio\Installer\vswhere.exe'
    $Vs = (Invoke-Native $VsWhere @(
        '-latest', '-products', '*',
        '-requires', 'Microsoft.VisualStudio.Component.VC.Tools.x86.x64',
        '-property', 'installationPath'
    ) | Select-Object -First 1)
    if (-not $Vs) { throw 'MSVC x64 build tools were not found.' }
    $Versions = Get-ChildItem -LiteralPath (Join-Path $Vs 'VC\Tools\MSVC') -Directory |
        Sort-Object Name -Descending
    foreach ($VersionDir in $Versions) {
        $Path = Join-Path $VersionDir.FullName 'bin\Hostx64\x64\dumpbin.exe'
        if (Test-Path -LiteralPath $Path -PathType Leaf) { return $Path }
    }
    throw 'dumpbin.exe was not found in the MSVC x64 toolchain.'
}

function Assert-StandaloneBinary {
    param([string] $Exe)
    $Dumpbin = Find-Dumpbin
    $Headers = Invoke-Native $Dumpbin @('/nologo', '/headers', $Exe)
    if (-not ($Headers -match '^\s*8664\s')) { throw 'Output is not an x86-64 PE executable.' }

    $Imports = Invoke-Native $Dumpbin @('/nologo', '/dependents', $Exe)
    $Unexpected = $Imports -match '^\s*(?:vcruntime[\w-]*|msvcp\d[\w-]*|msvcr\d[\w-]*|ucrtbased|python\d[\w-]*|libffi[\w-]*)\.dll\s*$'
    if ($Unexpected) { throw "Non-standalone runtime DLL import: $Unexpected" }
    $Imports | Write-Host
}

function Copy-Notices {
    param([object] $Metadata, [string] $Destination)
    $null = New-Item -ItemType Directory -Path $Destination
    $Index = [System.Collections.Generic.List[string]]::new()
    $Index.Add('Third-party components for aor-python; versions from Cargo.lock.')
    $Index.Add('')
    $Included = @{}
    foreach ($Node in $Metadata.resolve.nodes) { $Included[$Node.id] = $true }

    foreach ($Package in ($Metadata.packages | Sort-Object name, version)) {
        if (-not $Included.ContainsKey($Package.id) -or -not $Package.source) { continue }
        $Root = Split-Path -Parent $Package.manifest_path
        $Name = "$($Package.name)-$($Package.version)"
        $Index.Add("$Name | $($Package.license) | $($Package.repository)")
        $Files = @(Get-ChildItem -LiteralPath $Root -File |
            Where-Object Name -Match '^(?:LICENSE|LICENCE|COPYING|NOTICE|COPYRIGHT|AUTHORS)(?:[-_.].*)?$')
        $Special = switch ($Package.name) {
            'rustpython-pylib' { Join-Path $Root 'Lib\PSF-LICENSE' }
            'libffi-sys' { Join-Path $Root 'libffi\LICENSE' }
        }
        foreach ($Path in $Special) { $Files += Get-Item -LiteralPath $Path }
        if ($Files.Count -gt 0) {
            $LicenseDir = New-Item -ItemType Directory -Path (Join-Path $Destination $Name)
            foreach ($File in $Files) {
                Copy-Item -LiteralPath $File.FullName -Destination $LicenseDir.FullName
            }
        }
    }
    $Index | Set-Content -LiteralPath (Join-Path $Destination 'DEPENDENCIES.txt') -Encoding utf8

    foreach ($Required in @(
        'rustpython-0.6.0\LICENSE',
        'rustpython-pylib-0.6.0\PSF-LICENSE',
        'libffi-sys-4.2.0\LICENSE'
    )) {
        if (-not (Test-Path -LiteralPath (Join-Path $Destination $Required) -PathType Leaf)) {
            throw "Required upstream license not included: $Required"
        }
    }

    $Sysroot = Invoke-Native 'rustc' @("+$Toolchain", '--print', 'sysroot')
    $RustDoc = Join-Path $Sysroot 'share\doc\rust'
    $RustNotices = New-Item -ItemType Directory -Path (Join-Path $Destination 'rust-standard-library')
    Copy-Item -LiteralPath (Join-Path $RustDoc 'COPYRIGHT-library.html') -Destination $RustNotices.FullName
    Copy-Item -LiteralPath (Join-Path $RustDoc 'licenses') -Destination $RustNotices.FullName -Recurse
}

function Test-Interpreter {
    param([string] $Exe, [string] $Driver)
    $SavedPath = $env:PATH
    try {
        # The test driver is addressed by full path. The tested interpreter
        # can find Windows system libraries but no Python or Rust tool on PATH.
        $env:PATH = "$env:SystemRoot\System32;$env:SystemRoot"
        $VersionInfo = Invoke-Native $Exe @('--version')
        if (-not ($VersionInfo -match 'RustPython')) { throw 'Expected RustPython --version output.' }
        $VersionInfo | Write-Host
        Invoke-Native $Driver @(
            '-I', (Join-Path $Project 'tests\smoke.py'), '--expect-implementation',
            'rustpython', '--timeout', '45', '--', $Exe
        ) | Write-Host
    }
    finally { $env:PATH = $SavedPath }
}

function Test-Installer {
    param([string] $InstallerFile, [string] $Driver)
    $InstallDir = Join-Path $Stage 'test install with spaces'
    $Log = Join-Path $Stage 'installation test.log'
    $UserPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    $MachinePath = [Environment]::GetEnvironmentVariable('Path', 'Machine')
    $Options = @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART')
    $InstallerOpts = $Options + @('/NOICONS', '/LANG=english',
        ('/DIR="{0}"' -f $InstallDir), ('/LOG="{0}"' -f $Log))
    $InstallerProcess = Start-Process -FilePath $InstallerFile -Wait -PassThru -ArgumentList $InstallerOpts
    if ($InstallerProcess.ExitCode -ne 0) {
        if (Test-Path -LiteralPath $Log) { Get-Content -LiteralPath $Log -Tail 50 | Write-Host }
        throw "Installer exit code: $($InstallerProcess.ExitCode)"
    }

    $Installed = Join-Path $InstallDir 'aor-python.exe'
    $Uninstaller = Join-Path $InstallDir 'unins000.exe'
    try {
        if (-not (Test-Path -LiteralPath $Installed -PathType Leaf)) {
            throw 'The installer did not install aor-python.exe to the requested directory.'
        }
        $PayloadHash = (Get-FileHash -LiteralPath (Join-Path $Stage 'payload\aor-python.exe') -Algorithm SHA256).Hash
        $InstalledHash = (Get-FileHash -LiteralPath $Installed -Algorithm SHA256).Hash
        if ($PayloadHash -ne $InstalledHash) { throw 'Installed binary does not match the tested payload.' }
        Test-Interpreter $Installed $Driver
        if (
            [Environment]::GetEnvironmentVariable('Path', 'User') -ne $UserPath -or
            [Environment]::GetEnvironmentVariable('Path', 'Machine') -ne $MachinePath
        ) { throw 'The installer unexpectedly modified PATH.' }
    }
    finally {
        if (Test-Path -LiteralPath $Uninstaller -PathType Leaf) {
            $Uninstall = Start-Process -FilePath $Uninstaller -Wait -PassThru -ArgumentList $Options
            if ($Uninstall.ExitCode -ne 0) { throw "Uninstaller exit code: $($Uninstall.ExitCode)" }
        }
    }
    if (Test-Path -LiteralPath $Installed) { throw 'Uninstall left the installed program behind.' }
}

# Preflight both tools before running the long Windows release build.
$TestDriver = Find-CPython
$InnoSetup = Find-InnoSetup

$SavedTargetDir = $env:CARGO_TARGET_DIR
$SavedRustflags = $env:RUSTFLAGS
$SavedEncodedRustflags = $env:CARGO_ENCODED_RUSTFLAGS
try {
    $null = New-Item -ItemType Directory -Path $Stage
    $env:CARGO_TARGET_DIR = Join-Path $Stage 'target'
    # With an explicit --target this applies to target crates, not build scripts.
    $env:RUSTFLAGS = '-C target-feature=+crt-static'
    $env:CARGO_ENCODED_RUSTFLAGS = $null
    Invoke-Native 'rustup' @('toolchain', 'install', $Toolchain, '--profile', 'minimal')
    $PackageOnly = Invoke-Native 'cargo' @("+$Toolchain", 'metadata', '--locked', '--format-version', '1',
        '--no-deps', '--manifest-path', $Manifest) | ConvertFrom-Json
    $Version = ($PackageOnly.packages | Where-Object Name -EQ 'aor-python').version
    if ($Version -notmatch '^\d+\.\d+\.\d+$') { throw 'Invalid aor-python version in Cargo.toml.' }
    if ($ExpectedVersion -and $Version -cne $ExpectedVersion) {
        throw "Release version $ExpectedVersion does not match Cargo.toml ($Version)."
    }

    Invoke-Native 'cargo' @("+$Toolchain", 'build', '--locked', '--release', '--jobs', '2',
        '--target', $Target, '--manifest-path', $Manifest)
    $NativeExe = Join-Path $env:CARGO_TARGET_DIR "$Target\release\aor-python.exe"
    Assert-StandaloneBinary $NativeExe
    Test-Interpreter $NativeExe $TestDriver

    $Payload = New-Item -ItemType Directory -Path (Join-Path $Stage 'payload')
    Copy-Item -LiteralPath $NativeExe -Destination $Payload.FullName
    $Metadata = Invoke-Native 'cargo' @("+$Toolchain", 'metadata', '--locked', '--format-version', '1',
        '--filter-platform', $Target, '--manifest-path', $Manifest) | ConvertFrom-Json
    Copy-Notices $Metadata (Join-Path $Payload.FullName 'notices')

    $Setup = Join-Path $Stage 'setup.iss'
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'setup.iss') -Destination $Setup
    Invoke-Native $InnoSetup @("/DAppVersion=$Version", $Setup)
    $SetupName = "aor-python-setup-$Version-windows-x64.exe"
    $SetupExe = Join-Path (Join-Path $Stage 'dist') $SetupName
    if (-not (Test-Path -LiteralPath $SetupExe -PathType Leaf)) { throw 'Installer EXE was not produced.' }
    if ($SmokeInstall) { Test-Installer $SetupExe $TestDriver }

    $null = New-Item -ItemType Directory -Path $OutDir -Force
    Copy-Item -LiteralPath $SetupExe -Destination $OutDir
    $Digest = (Get-FileHash -LiteralPath $SetupExe -Algorithm SHA256).Hash.ToLowerInvariant()
    "$Digest  $SetupName" | Set-Content -LiteralPath (Join-Path $OutDir 'SHA256SUMS.txt') -Encoding ascii
    Write-Host "Installer: $(Join-Path $OutDir $SetupName)"
    if ($env:GITHUB_OUTPUT) {
        "version=$Version" | Add-Content -LiteralPath $env:GITHUB_OUTPUT -Encoding utf8
    }
}
finally {
    $env:CARGO_TARGET_DIR = $SavedTargetDir
    $env:RUSTFLAGS = $SavedRustflags
    $env:CARGO_ENCODED_RUSTFLAGS = $SavedEncodedRustflags
    if (Test-Path -LiteralPath $Stage) { Remove-Item -LiteralPath $Stage -Recurse -Force }
}
