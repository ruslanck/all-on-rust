#Requires -Version 7.0
[CmdletBinding()]
param(
    [string] $OutDir = (Join-Path (Get-Location) 'release-assets'),
    [string] $ExpectedVersion = '0.2.0',
    [switch] $SmokeInstall
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
if (-not $IsWindows -or [Runtime.InteropServices.RuntimeInformation]::OSArchitecture -ne 'X64') { throw 'Build requires x64 Windows.' }
if ($ExpectedVersion -cne '0.2.0') { throw 'Unsupported release version.' }
if ($SmokeInstall -and $env:GITHUB_ACTIONS -ne 'true') { throw 'Installer smoke test is reserved for the disposable CI runner.' }

$Project = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$OutDir = [IO.Path]::GetFullPath($OutDir)
$Target = 'x86_64-pc-windows-gnu'
$Lock = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'downloads.json') -Raw | ConvertFrom-Json
$BaseTemp = if ($env:RUNNER_TEMP) { $env:RUNNER_TEMP } else { [IO.Path]::GetTempPath() }
$Stage = Join-Path $BaseTemp ('py2rust oneclick ' + [Guid]::NewGuid().ToString('N').Substring(0,12))
$Download = Join-Path $Stage 'downloads'
$Tools = Join-Path $Stage 'tools'
$Payload = Join-Path $Stage 'payload'
$SystemPath = "$env:SystemRoot\System32;$env:SystemRoot"
$Utf8 = [Text.UTF8Encoding]::new($false)
$SavedPath = $env:PATH
$SavedProxy = @{}
foreach ($n in 'HTTP_PROXY','HTTPS_PROXY','ALL_PROXY','NO_PROXY') { $SavedProxy[$n] = [Environment]::GetEnvironmentVariable($n,'Process') }

function Run-Capture {
    param([string] $Program, [string[]] $Argv, [string] $Cwd = $Stage, [int] $Timeout = 240,
          [hashtable] $Environment = @{})
    $si = [Diagnostics.ProcessStartInfo]::new()
    $si.FileName = $Program
    $si.UseShellExecute = $false
    $si.CreateNoWindow = $true
    $si.WorkingDirectory = $Cwd
    $si.RedirectStandardOutput = $true
    $si.RedirectStandardError = $true
    $si.StandardOutputEncoding = $Utf8
    $si.StandardErrorEncoding = $Utf8
    foreach ($arg in $Argv) { $si.ArgumentList.Add($arg) }
    foreach ($key in $Environment.Keys) {
        if ($null -eq $Environment[$key]) { $null = $si.Environment.Remove($key) }
        else { $si.Environment[$key] = [string]$Environment[$key] }
    }
    $process = [Diagnostics.Process]::new()
    $process.StartInfo = $si
    if (-not $process.Start()) { throw "Cannot start $Program" }
    try {
        $stdout = $process.StandardOutput.ReadToEndAsync()
        $stderr = $process.StandardError.ReadToEndAsync()
        if (-not $process.WaitForExit($Timeout*1000)) {
            try { $process.Kill($true) } catch {}
            throw "Timed out: $Program after $Timeout seconds."
        }
        $process.WaitForExit()
        [PSCustomObject]@{ ExitCode=$process.ExitCode; Stdout=$stdout.GetAwaiter().GetResult(); Stderr=$stderr.GetAwaiter().GetResult() }
    } finally { $process.Dispose() }
}
function Require-OK {
    param($Result,[string] $Label)
    if ($Result.ExitCode -ne 0) { throw "$Label exited $($Result.ExitCode): $($Result.Stdout)`n$($Result.Stderr)" }
}
function Write-Text([string] $Path,[string] $Text) { [IO.File]::WriteAllText($Path,$Text,$Utf8) }
function Sha([string] $Path) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant() }
function Exact([string] $Text) { $Text.Replace("`r`n","`n") }
function Registry-Snapshot([string] $Key) {
    if (-not (Test-Path -LiteralPath $Key)) { return '<absent>' }
    $o = Get-ItemProperty -LiteralPath $Key
    $v = [ordered]@{}
    foreach ($p in ($o.PSObject.Properties | Where-Object Name -NotMatch '^PS(Path|ParentPath|ChildName|Drive|Provider)$' | Sort-Object Name)) { $v[$p.Name] = $p.Value }
    return ($v | ConvertTo-Json -Compress -Depth 6)
}
function Rust-Env([string] $Root) {
    $bin = Join-Path $Root "rust\lib\rustlib\$Target\bin\self-contained"
    return @{ PATH="$bin;$(Join-Path $Root 'rust\bin');$SystemPath"; RUSTFLAGS=$null; RUSTC_WRAPPER=$null; RUSTC_WORKSPACE_WRAPPER=$null; CARGO_HOME=$null; RUSTUP_HOME=$null }
}
function Rust-Args([string] $Root,[string] $Source,[string] $Output,[bool] $Optimize=$true) {
    $bin = Join-Path $Root "rust\lib\rustlib\$Target\bin\self-contained\x86_64-w64-mingw32-gcc.exe"
    $a = @('--edition=2021','--target',$Target,'--sysroot',(Join-Path $Root 'rust'),'-C','link-self-contained=yes','-C','target-feature=+crt-static','-C',"linker=$bin")
    if ($Optimize) {$a += '-O'}
    return $a + @('--crate-name','aor_py2rust',$Source,'-o',$Output)
}
function Compare-Tree ([string] $From,[string] $To) {
    foreach ($f in (Get-ChildItem -LiteralPath $From -File -Recurse)) {
        $rel = [IO.Path]::GetRelativePath($From,$f.FullName)
        $dst = Join-Path $To $rel
        if (-not (Test-Path -LiteralPath $dst -PathType Leaf) -or (Sha $f.FullName) -cne (Sha $dst)) { throw "Installed hash mismatch: $rel" }
    }
}
function Test-Installed([string] $Setup) {
    $Install = Join-Path $Stage 'installed Py2Rust with spaces'
    $TestDir = Join-Path $Stage 'fixture sources with spaces'
    $null = New-Item -ItemType Directory -Path $TestDir
    $Log = Join-Path $Stage 'install.log'
    $UserPath = [Environment]::GetEnvironmentVariable('Path','User')
    $MachinePath = [Environment]::GetEnvironmentVariable('Path','Machine')
    $keys = @('HKCU:\Software\Classes\.py','HKLM:\Software\Classes\.py','HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\.py\UserChoice')
    $before = @{}
    foreach($key in $keys) { $before[$key] = Registry-Snapshot $key }
    $mode = @('/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/NOICONS','/LANG=english')
    # This is the actual released setup, which downloads pinned official tools.
    $i = Run-Capture $Setup ($mode + @("/DIR=$Install","/LOG=$Log")) -Timeout 1800 -Environment @{PATH=$SystemPath}
    if ($i.ExitCode -ne 0) {
        if (Test-Path -LiteralPath $Log) { Get-Content -LiteralPath $Log -Tail 80 | Write-Host }
        Require-OK $i 'Installer'
    }
    $App = Join-Path $Install 'aor-py2rust.exe'
    $Uninstall = Join-Path $Install 'unins000.exe'
    try {
        Compare-Tree $Payload $Install
        Compare-Tree (Join-Path $Tools 'python') (Join-Path $Install 'python')
        Compare-Tree (Join-Path $Tools 'rust') (Join-Path $Install 'rust')
        if (-not (Test-Path -LiteralPath $App -PathType Leaf)) { throw 'Launcher missing.' }
        $Offline = @{PATH=$SystemPath; PYTHONPATH=$null; PYTHONHOME=$null; RUSTFLAGS=$null; RUSTUP_HOME=$null; CARGO_HOME=$null; HTTP_PROXY='http://127.0.0.1:9';HTTPS_PROXY='http://127.0.0.1:9';ALL_PROXY='http://127.0.0.1:9';NO_PROXY=''}
        $Self = Run-Capture $App @('--self-test') -Cwd $TestDir -Timeout 240 -Environment $Offline
        Require-OK $Self 'Launcher self-test'
        if ((Exact $Self.Stdout) -cne "Py2Rust one-click SELF-TEST OK`n") { throw "Unexpected self-test output: $($Self.Stdout) $($Self.Stderr)" }
        # Verify the bundled engine and examples from the actual installed copy,
        # not just the build stage. The audit never executes example Python.
        $InstalledPython=Join-Path $Install 'python\python.exe'
        $InstalledEngine=Join-Path $Install 'engine'
        $InstalledSnapshot=Join-Path $Install 'ENGINE-SNAPSHOT.json'
        $verified=Run-Capture $InstalledPython @('-I','-B',(Join-Path $PSScriptRoot 'audit_payload.py'),$InstalledEngine,$InstalledSnapshot) -Cwd $TestDir -Timeout 240 -Environment $Offline
        Require-OK $verified 'Installed engine and examples inventory'; $verified.Stdout | Write-Host
        $exampleDir=Join-Path $InstalledEngine 'examples\libraries'
        $cases=@(
            @{'File'='001_math.py'; 'Output'="9.0`n9`n"},
            @{'File'='239_sklearn.py'; 'Output'="2 2 2.0`n"},
            @{'File'='240_statsmodels.py'; 'Output'="2.3333333333333335`n"}
        )
        foreach ($case in $cases) {
            $exampleSource=Join-Path $exampleDir $case.File
            $inputSHA=Sha $exampleSource
            $actual=Run-Capture $App @('--run-file',$exampleSource) -Cwd $TestDir -Timeout 240 -Environment $Offline
            Require-OK $actual "Installed example $($case.File)"
            if ((Exact $actual.Stdout) -cne $case.Output -or (Sha $exampleSource) -cne $inputSHA) { throw "Installed example mismatch: $($case.File) $($actual.Stdout) $($actual.Stderr)" }
            Write-Host "PASS installed example $($case.File)"
        }
        # Actual launcher SVG export: explicit destination, no overwrite and no
        # leaked out.svg in the input or caller directory.
        $plot=Join-Path $exampleDir '088_matplotlib.py'
        $plotSHA=Sha $plot
        $export=Join-Path $TestDir 'verified graph.svg'
        $expectedSvg=Join-Path $exampleDir 'expected\088_expected.svg'
        $svg=Run-Capture $App @('--export-svg',$plot,$export) -Cwd $TestDir -Timeout 240 -Environment $Offline
        Require-OK $svg 'Installed SVG export'
        if ((Exact $svg.Stdout) -cne "7`n" -or -not(Test-Path -LiteralPath $export -PathType Leaf) -or (Sha $export) -cne (Sha $expectedSvg) -or (Sha $plot) -cne $plotSHA) { throw 'Installed SVG export or source/hash mismatch.' }
        $exportSHA=Sha $export
        $duplicate=Run-Capture $App @('--export-svg',$plot,$export) -Cwd $TestDir -Timeout 240 -Environment $Offline
        if ($duplicate.ExitCode -eq 0 -or (Sha $export) -cne $exportSHA) { throw 'SVG exporter overwrote existing output.' }
        $absent=Join-Path $TestDir 'must not exist.svg'
        $noGraph=Run-Capture $App @('--export-svg',(Join-Path $exampleDir '001_math.py'),$absent) -Cwd $TestDir -Timeout 240 -Environment $Offline
        if ($noGraph.ExitCode -eq 0 -or (Test-Path -LiteralPath $absent) -or (Test-Path -LiteralPath (Join-Path $TestDir 'out.svg')) -or (Test-Path -LiteralPath (Join-Path $exampleDir 'out.svg'))) { throw 'Unexpected SVG export or leaked temporary output.' }
        Write-Host 'PASS actual SVG export, exact reference hash, no overwrite, non-plot rejection.'
        $good = Join-Path $TestDir 'ordinary script.py'
        Write-Text $good @'
from inflect import engine as E
import sys
n = 6 * 7
print(E().plural("child"), n)
print(sys.argv[1])
'@
        $sourceSHA = Sha $good
        $result = Run-Capture $App @('--run-file',$good,'argument with spaces') -Cwd $TestDir -Timeout 240 -Environment $Offline
        Require-OK $result 'Launcher ordinary source'
        if ((Exact $result.Stdout) -cne "children 42`nargument with spaces`n") { throw "Unexpected native output: $($result.Stdout) $($result.Stderr)" }
        if ((Sha $good) -cne $sourceSHA) { throw 'Launcher changed input source.' }

        $bad = Join-Path $TestDir 'unsupported script.py'
        $marker = Join-Path $TestDir 'MUST-NOT-BE-CREATED.txt'
        $literal = $marker | ConvertTo-Json -Compress
        # The converter must never execute user Python even when rejecting it.
        Write-Text $bad "open($literal,'w')`nprint('MUST-NOT-RUN')`n"
        $badHash=Sha $bad
        $failure=Run-Capture $App @('--run-file',$bad) -Cwd $TestDir -Timeout 240 -Environment $Offline
        if ($failure.ExitCode -eq 0 -or $failure.Stdout.Contains('MUST-NOT-RUN') -or (Test-Path -LiteralPath $marker) -or (Sha $bad) -cne $badHash -or -not $failure.Stderr) {
            throw "Unsupported source did not fail atomically: $($failure.Stdout) $($failure.Stderr)"
        }
        Write-Host "Unsupported source rejected without Python execution."

        $runtimeBad=Join-Path $TestDir 'runtime division error.py'
        Write-Text $runtimeBad "print('prefix')`nprint(7 // 0)`n"
        $failedNative=Run-Capture $App @('--run-file',$runtimeBad) -Cwd $TestDir -Timeout 240 -Environment $Offline
        if ($failedNative.ExitCode -eq 0 -or (Exact $failedNative.Stdout) -cne "prefix`n" -or -not $failedNative.Stderr) { throw "Runtime failure handling incorrect: $($failedNative.Stdout) $($failedNative.Stderr)" }

        # Persist an independent synthetic native PE to prove actual translation,
        # compilation and execution without a Python runtime or tools on PATH.
        $Py=Join-Path $Install 'python\python.exe'
        $Engine=Join-Path $Install 'engine\py2rust.py'
        $Rust=Join-Path $Install 'rust\bin\rustc.exe'
        $Rs=Join-Path $TestDir 'independent result.rs'
        $Exe=Join-Path $TestDir 'independent result.exe'
        $x=Run-Capture $Py @('-I',$Engine,$good,'-o',$Rs) -Cwd $TestDir -Environment $Offline
        Require-OK $x 'Installed converter'
        $compileEnv=Rust-Env $Install
        $x=Run-Capture $Rust (Rust-Args $Install $Rs $Exe) -Cwd $TestDir -Environment $compileEnv
        Require-OK $x 'Installed self-contained Rust compiler'
        $x=Run-Capture $Py @('-I',(Join-Path $PSScriptRoot 'check_pe.py'),$App,$Exe) -Cwd $TestDir -Environment $Offline
        Require-OK $x 'PE imports audit'; $x.Stdout | Write-Host
        $native = Run-Capture $Exe @($good,'argument with spaces') -Cwd $TestDir -Environment $Offline
        Require-OK $native 'Independent native PE'
        if ((Exact $native.Stdout) -cne "children 42`nargument with spaces`n") { throw 'Independent native stdout differed.' }
        if ([Environment]::GetEnvironmentVariable('Path','User') -cne $UserPath -or [Environment]::GetEnvironmentVariable('Path','Machine') -cne $MachinePath) { throw 'Installer unexpectedly modified PATH.' }
        foreach($key in $keys) { if ((Registry-Snapshot $key) -cne $before[$key]) { throw "Installer changed a Python association: $key" } }
        # Ensure none of the copied example or engine payload files changed
        # during launcher tests. Compare before creating unrelated user files.
        Compare-Tree $Payload $Install
        $verified=Run-Capture $InstalledPython @('-I','-B',(Join-Path $PSScriptRoot 'audit_payload.py'),$InstalledEngine,$InstalledSnapshot) -Cwd $TestDir -Timeout 240 -Environment $Offline
        Require-OK $verified 'Installed payload unchanged after tests'; $verified.Stdout | Write-Host
        $sentinel = Join-Path $Install 'user file keep.txt'
        $nested = Join-Path $Install 'python\user file keep.txt'
        Write-Text $sentinel 'keep'
        Write-Text $nested 'keep'
    } finally {
        if (Test-Path -LiteralPath $Uninstall -PathType Leaf) {
            $u=Run-Capture $Uninstall @('/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART') -Timeout 300 -Environment @{PATH=$SystemPath}
            Require-OK $u 'Uninstaller'
        }
    }
    if (Test-Path -LiteralPath $App) { throw 'Uninstall left the launcher behind.' }
    if (Test-Path -LiteralPath (Join-Path $Install 'rust\bin\rustc.exe')) { throw 'Uninstall left installed compiler behind.' }
    if (Test-Path -LiteralPath (Join-Path $Install 'python\python.exe')) { throw 'Uninstall left installed Python behind.' }
    if (-not (Test-Path -LiteralPath $good) -or (Sha $good) -cne $sourceSHA) { throw 'Uninstall touched the user source.' }
    if (-not(Test-Path -LiteralPath $sentinel) -or -not(Test-Path -LiteralPath $nested)) { throw 'Uninstall deleted an unrelated user file.' }
    if ([Environment]::GetEnvironmentVariable('Path','User') -cne $UserPath -or [Environment]::GetEnvironmentVariable('Path','Machine') -cne $MachinePath) { throw 'Uninstall changed PATH.' }
    foreach($key in $keys) { if ((Registry-Snapshot $key) -cne $before[$key]) { throw "Uninstall changed Python association: $key" } }
    Write-Host 'PASS actual installer download, full installed file hashes, headless launcher, unsupported/failed native paths, independent PE, PATH/association and uninstall checks.'
}

try {
    $null=New-Item -ItemType Directory -Path $Stage,$Download,$Payload
    $curl=Join-Path $env:SystemRoot 'System32\curl.exe'
    foreach ($a in $Lock.artifacts) {
        $dst=Join-Path $Download $a.file
        $x=Run-Capture $curl @('--fail','--location','--silent','--show-error','--retry','2','--connect-timeout','30','--max-time','360',$a.url,'-o',$dst) -Timeout 480
        Require-OK $x "Official download $($a.file)"
        if ((Sha $dst) -cne $a.sha256) { throw "SHA-256 mismatch: $($a.file)" }
        Write-Host "Verified $($a.file) $($a.sha256)"
    }
    $bootstrap=Join-Path $Stage 'bootstrap-python'
    Expand-Archive -LiteralPath (Join-Path $Download 'python-3.12.10-embed-amd64.zip') -DestinationPath $bootstrap
    $py=Join-Path $bootstrap 'python.exe'
    $x=Run-Capture $py @('-I',(Join-Path $PSScriptRoot 'prepare_tools.py'),$Download,$Tools) -Timeout 240 -Environment @{PATH=$SystemPath;PYTHONHOME=$null;PYTHONPATH=$null}
    Require-OK $x 'Tool assembly'; $x.Stdout | Write-Host
    $py=Join-Path $Tools 'python\python.exe'
    $rust=Join-Path $Tools 'rust\bin\rustc.exe'
    $x=Run-Capture $py @('-I','-c','import sys; assert sys.implementation.name=="cpython" and sys.version_info[:3]==(3,12,10); print(sys.version)') -Environment @{PATH=$SystemPath;PYTHONHOME=$null;PYTHONPATH=$null}
    Require-OK $x 'Pinned CPython preflight';$x.Stdout | Write-Host
    $x=Run-Capture $rust @('--version','--verbose') -Environment (Rust-Env $Tools)
    Require-OK $x 'Pinned Rust preflight'
    if ($x.Stdout -notmatch 'rustc 1\.96\.0' -or $x.Stdout -notmatch 'host: x86_64-pc-windows-gnu') { throw 'Unexpected Rust compiler.' }

    $engine=Join-Path $Payload 'engine'
    $null=New-Item -ItemType Directory -Path $engine
    # Snapshot exact tested main, including native modules, roadmap and reference examples.
    Copy-Item -LiteralPath (Join-Path $Project 'py2rust.py'),(Join-Path $Project 'runtime.rs'),(Join-Path $Project 'README.md'),(Join-Path $Project 'TELEGRAM.md'),(Join-Path $Project 'telebot_to_rust.py') -Destination $engine
    Copy-Item -LiteralPath (Join-Path $Project 'native'),(Join-Path $Project 'roadmap'),(Join-Path $Project 'examples') -Destination $engine -Recurse
    $snapshot=Join-Path $PSScriptRoot 'ENGINE-SNAPSHOT.json'
    $audit=Join-Path $PSScriptRoot 'audit_payload.py'
    $x=Run-Capture $py @('-I','-B',$audit,$engine,$snapshot) -Environment @{PATH=$SystemPath;PYTHONHOME=$null;PYTHONPATH=$null}
    Require-OK $x 'Exact engine and examples snapshot';$x.Stdout | Write-Host
    Copy-Item -LiteralPath $snapshot -Destination $Payload
    if (@(Get-ChildItem -LiteralPath $engine -Recurse -File | Where-Object Name -Match '\.pyc$').Count -gt 0){throw 'Unexpected generated bytecode in engine.'}
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'THIRD-PARTY-SOURCES.md'),(Join-Path $PSScriptRoot 'INSTALL-NETWORK.txt'),(Join-Path $PSScriptRoot 'downloads.json') -Destination $Payload
    $launcher=Join-Path $Project 'launcher\main.rs'
    $app=Join-Path $Payload 'aor-py2rust.exe'
    $x=Run-Capture $rust (Rust-Args $Tools $launcher $app) -Environment (Rust-Env $Tools)
    Require-OK $x 'GUI launcher compilation'
    $x=Run-Capture $py @('-I',(Join-Path $PSScriptRoot 'check_pe.py'),$app) -Environment @{PATH=$SystemPath}
    Require-OK $x 'Launcher PE audit';$x.Stdout|Write-Host

    # Compile an installer that contains only the project, lock and assembler.
    # No CPython/Rust/GNU binaries are republished in Setup; the user downloads
    # their upstream releases automatically. Each exact external file is logged
    # by Inno for rollback and uninstall (unrelated user files remain untouched).
    foreach ($name in 'setup.iss','prepare_tools.py','downloads.json','INSTALL-NETWORK.txt') {
        Copy-Item -LiteralPath (Join-Path $PSScriptRoot $name) -Destination $Stage
    }
    $entries=[Collections.Generic.List[string]]::new()
    foreach ($f in (Get-ChildItem -LiteralPath $Tools -Recurse -File | Sort-Object FullName)) {
        $relative=[IO.Path]::GetRelativePath($Tools,$f.FullName)
        $subdir=[IO.Path]::GetDirectoryName($relative)
        if ($relative -match '["{}\r\n]') {throw 'Unexpected archive path for installer manifest.'}
        $entries.Add(('Source: "{{tmp}}\toolpayload\{0}"; DestDir: "{{app}}\{1}"; ExternalSize: {2}; Flags: external ignoreversion' -f $relative,$subdir,$f.Length))
    }
    Write-Text (Join-Path $Stage 'tools-files.iss') ($entries -join "`r`n")
    $add=[Collections.Generic.List[string]]::new()
    foreach($a in $Lock.artifacts) {$add.Add(("    ToolDownloadPage.Add('{0}', '{1}', '{2}');" -f $a.url,$a.file,$a.sha256))}
    Write-Text (Join-Path $Stage 'downloads-add.iss') ($add -join "`r`n")
    $Inno=Join-Path ([Environment]::GetEnvironmentVariable('ProgramFiles(x86)')) 'Inno Setup 6\ISCC.exe'
    if (-not(Test-Path -LiteralPath $Inno -PathType Leaf)) { $Inno=(Get-Command ISCC.exe -CommandType Application -ErrorAction Stop | Select-Object -First 1).Path }
    Write-Host "Inno compiler: $((Get-Item -LiteralPath $Inno).VersionInfo.FileVersion)"
    $x=Run-Capture $Inno @("/DAppVersion=$ExpectedVersion",(Join-Path $Stage 'setup.iss')) -Timeout 240
    Require-OK $x 'Inno compiler';$x.Stdout|Write-Host
    $Name="py2rust-oneclick-setup-$ExpectedVersion-windows-x64.exe"
    $Setup=Join-Path $Stage "dist\$Name"
    if (-not(Test-Path -LiteralPath $Setup -PathType Leaf)) { throw 'Installer EXE was not produced.' }
    if ($SmokeInstall) { Test-Installed $Setup }
    $null=New-Item -ItemType Directory -Path $OutDir -Force
    Copy-Item -LiteralPath $Setup -Destination $OutDir
    "$(Sha $Setup)  $Name" | Set-Content -LiteralPath (Join-Path $OutDir 'SHA256SUMS.txt') -Encoding ascii
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'THIRD-PARTY-SOURCES.md'),(Join-Path $PSScriptRoot 'ENGINE-SNAPSHOT.json') -Destination $OutDir
    if ($env:GITHUB_OUTPUT) {"version=$ExpectedVersion" | Add-Content -LiteralPath $env:GITHUB_OUTPUT -Encoding utf8 }
}
finally {
    $env:PATH=$SavedPath
    foreach ($n in $SavedProxy.Keys){[Environment]::SetEnvironmentVariable($n,$SavedProxy[$n],'Process')}
    if (Test-Path -LiteralPath $Stage) {Remove-Item -LiteralPath $Stage -Recurse -Force}
}
