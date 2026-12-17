param([switch]$SkipTests)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
if ($env:OS -ne 'Windows_NT') { throw 'This build must run on Windows.' }

function Invoke-Python {
    param([string[]]$PythonArgs)
    & $script:PythonPath @PythonArgs
    if ($LASTEXITCODE -ne 0) { throw "Python command failed ($LASTEXITCODE)." }
}

function Invoke-SelfTest {
    param([string]$Executable, [string]$Report)
    $process = Start-Process -FilePath $Executable -ArgumentList @('--self-test', '--report', "`"$Report`"") -PassThru
    if (-not $process.WaitForExit(120000)) {
        Stop-Process -Id $process.Id -ErrorAction SilentlyContinue
        throw "Packaged startup check timed out: $Executable"
    }
    if ($process.ExitCode -ne 0 -or -not (Test-Path $Report)) {
        throw "Packaged startup check failed: $Executable"
    }
    $result = Get-Content $Report -Raw | ConvertFrom-Json
    if (-not $result.ok) { throw $result.error }
}

function Invoke-UpdateSmokeTest {
    param(
        [string]$Installer,
        [string]$Directory,
        [ValidateSet('installed', 'portable')][string]$Mode,
        [string]$ExpectedHash
    )
    $target = Join-Path $Directory 'DeskPaw.exe'
    # A different payload ensures a successful no-op cannot pass this check.
    [System.IO.File]::WriteAllText($target, 'DeskPaw update smoke fixture')
    $arguments = @(
        '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/NOCLOSEAPPLICATIONS',
        '/NORESTARTAPPLICATIONS', "/DIR=`"$Directory`"", "/DESKPAWUPDATE=$Mode"
    )
    # Simulate the delay between starting Setup and the old process exiting.
    $lock = [System.IO.File]::OpenRead($target)
    try {
        $update = Start-Process -FilePath $Installer -ArgumentList $arguments -PassThru
        Start-Sleep -Seconds 2
    } finally {
        $lock.Dispose()
    }
    if (-not $update.WaitForExit(120000)) { throw "$Mode update timed out." }
    if ($update.ExitCode -ne 0 -or (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash -ne $ExpectedHash) {
        throw "$Mode update did not replace DeskPaw.exe with the verified build (exit $($update.ExitCode))."
    }
    Write-Host "Verified in-place $Mode update."
}

function Invoke-ManualUpgradeSmokeTest {
    param([string]$Installer, [string]$Directory, [string]$ExpectedHash)
    $target = Join-Path $Directory 'DeskPaw.exe'
    $marker = 'DeskPaw: waiting for existing executable'
    # Ordinary Setup without an update mode. Keep Restart Manager away from
    # the test host, which deliberately owns the first conflicting handle.
    $arguments = @(
        '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/NOICONS',
        '/NOCLOSEAPPLICATIONS', "/DIR=`"$Directory`""
    )

    # A different payload rules out reporting success without installing.
    [System.IO.File]::WriteAllText($target, 'Previous DeskPaw build')
    $log = "$Directory-release.log"
    $lock = [System.IO.File]::OpenRead($target)
    try {
        $upgrade = Start-Process -FilePath $Installer -ArgumentList ($arguments + "/LOG=`"$log`"") -PassThru
        # Release only after Setup has observed the lock, regardless of startup time.
        $deadline = [DateTime]::UtcNow.AddSeconds(15)
        while (-not $upgrade.HasExited -and [DateTime]::UtcNow -lt $deadline) {
            if ((Test-Path -LiteralPath $log) -and
                ((Get-Content -LiteralPath $log -Raw -ErrorAction SilentlyContinue) -like "*$marker*")) { break }
            Start-Sleep -Milliseconds 150
        }
    } finally {
        $lock.Dispose()
    }
    if (-not $upgrade.WaitForExit(120000)) { throw "Manual upgrade timed out. See $log" }
    if ($upgrade.ExitCode -ne 0 -or -not (Select-String -LiteralPath $log -SimpleMatch $marker -Quiet) -or
        (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash -ne $ExpectedHash) {
        throw "Setup did not wait for and replace the unlocked file (exit $($upgrade.ExitCode)). See $log"
    }
    Write-Host 'Verified manual upgrade after a temporary lock.'
    Remove-Item -LiteralPath $log

    # Keep a real PyInstaller process running until Setup exits. Server mode
    # waits for stdin and needs no desktop session or saved pet settings.
    $log = "$Directory-running.log"
    $info = [System.Diagnostics.ProcessStartInfo]::new($target, '--mcp-excel-server')
    $info.UseShellExecute = $false
    $info.RedirectStandardInput = $true
    $info.RedirectStandardOutput = $true
    $info.RedirectStandardError = $true
    $server = [System.Diagnostics.Process]::Start($info)
    try {
        $blocked = Start-Process -FilePath $Installer -ArgumentList ($arguments + "/LOG=`"$log`"") -PassThru
        if (-not $blocked.WaitForExit(90000)) { throw "Setup did not stop on a running executable. See $log" }
        if ($server.HasExited) { throw 'DeskPaw exited before the lock check completed.' }
        # Inno exit 7 means preparation stopped before the installation phase.
        if ($blocked.ExitCode -ne 7 -or -not (Select-String -LiteralPath $log -SimpleMatch $marker -Quiet) -or
            (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash -ne $ExpectedHash) {
            throw "Expected a preflight failure and unchanged file (exit $($blocked.ExitCode)). See $log"
        }
    } finally {
        $server.StandardInput.Close()
        if (-not $server.WaitForExit(30000) -or $server.ExitCode -ne 0) {
            throw 'DeskPaw did not exit cleanly after closing the test pipe.'
        }
        $server.Dispose()
    }
    Write-Host 'Verified manual upgrade refused to replace a running DeskPaw (exit 7).'
    Remove-Item -LiteralPath $log

    # Access denied (Win32 error 5) can also occur without a running process.
    $log = "$Directory-readonly.log"
    $attributes = [System.IO.File]::GetAttributes($target)
    try {
        [System.IO.File]::SetAttributes($target, $attributes -bor [System.IO.FileAttributes]::ReadOnly)
        $blocked = Start-Process -FilePath $Installer -ArgumentList ($arguments + "/LOG=`"$log`"") -PassThru
        if (-not $blocked.WaitForExit(90000)) { throw "Read-only check timed out. See $log" }
        if ($blocked.ExitCode -ne 7 -or -not (Select-String -LiteralPath $log -SimpleMatch "$marker, error 5" -Quiet) -or
            (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash -ne $ExpectedHash) {
            throw "Expected access denied before replacement (exit $($blocked.ExitCode)). See $log"
        }
    } finally {
        [System.IO.File]::SetAttributes($target, $attributes)
    }
    Write-Host 'Verified manual upgrade preserved read-only DeskPaw.exe (Windows error 5).'
    Remove-Item -LiteralPath $log
}

function Find-InnoCompiler {
    $command = Get-Command ISCC.exe -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }
    foreach ($base in @(${env:ProgramFiles(x86)}, $env:ProgramFiles)) {
        if (-not $base) { continue }
        foreach ($version in @('Inno Setup 6', 'Inno Setup 7')) {
            $candidate = Join-Path $base "$version\ISCC.exe"
            if (Test-Path $candidate) { return $candidate }
        }
    }
    throw 'Inno Setup 6 or 7 is required. Install it from https://jrsoftware.org/isinfo.php.'
}

if (-not (Test-Path '.venv-win/Scripts/python.exe')) {
    py -3.12 -m venv .venv-win
    if ($LASTEXITCODE -ne 0) { throw 'Install Python 3.12 x64 with the Python launcher first.' }
}
$script:PythonPath = (Resolve-Path '.venv-win/Scripts/python.exe').Path
Invoke-Python -PythonArgs @('-m', 'pip', 'install', '-r', 'packaging/requirements-build.txt')
if (-not $SkipTests) {
    $env:QT_QPA_PLATFORM = 'offscreen'
    try { Invoke-Python -PythonArgs @('-m', 'unittest', 'discover', '-s', 'tests', '-q') }
    finally { Remove-Item Env:QT_QPA_PLATFORM -ErrorAction SilentlyContinue }
}
Invoke-Python -PythonArgs @('-m', 'PyInstaller', '--clean', '--noconfirm', 'packaging/DeskPaw.spec')
$exe = (Resolve-Path 'dist/DeskPaw.exe').Path
$report = Join-Path (Get-Location) 'dist/windows-self-test.json'
Invoke-SelfTest -Executable $exe -Report $report
$exeHash = Get-FileHash $exe -Algorithm SHA256
$exeHash | Format-List
Compress-Archive -Path $exe, 'docs/WINDOWS.md' -DestinationPath 'dist/DeskPaw-Windows-x64.zip' -Force

$iscc = Find-InnoCompiler
& $iscc 'packaging/DeskPaw.iss'
if ($LASTEXITCODE -ne 0) { throw "Inno Setup compilation failed ($LASTEXITCODE)." }
$setup = (Resolve-Path 'dist/DeskPaw-Setup-x64.exe').Path
Get-FileHash $setup -Algorithm SHA256 | Format-List

$installDir = Join-Path $env:TEMP ("DeskPaw install smoke " + [guid]::NewGuid().ToString('N'))
$install = Start-Process -FilePath $setup -ArgumentList @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/NOICONS', "/DIR=`"$installDir`"") -Wait -PassThru
if ($install.ExitCode -ne 0) { throw "Installer smoke check failed ($($install.ExitCode))." }
$installedExe = Join-Path $installDir 'DeskPaw.exe'
if ((Get-FileHash -LiteralPath $installedExe -Algorithm SHA256).Hash -ne $exeHash.Hash) {
    throw 'The installed DeskPaw.exe differs from the original package.'
}
Invoke-ManualUpgradeSmokeTest -Installer $setup -Directory $installDir -ExpectedHash $exeHash.Hash
Invoke-UpdateSmokeTest -Installer $setup -Directory $installDir -Mode installed -ExpectedHash $exeHash.Hash
$uninstallKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\GreenHuo.DeskPaw_is1'
$registeredDir = Get-ItemPropertyValue -LiteralPath $uninstallKey -Name InstallLocation
if ($registeredDir.TrimEnd('\') -ne $installDir) {
    throw 'The update did not preserve the registered installation directory.'
}
$installedReport = Join-Path (Get-Location) 'dist/windows-installer-self-test.json'
Invoke-SelfTest -Executable $installedExe -Report $installedReport
$uninstaller = Get-ChildItem -Path $installDir -Filter 'unins*.exe' -File | Select-Object -First 1
if (-not $uninstaller) { throw 'Installer did not create an uninstaller.' }
$uninstall = Start-Process -FilePath $uninstaller.FullName -ArgumentList @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART') -Wait -PassThru
if ($uninstall.ExitCode -ne 0 -or (Test-Path $installedExe)) { throw 'Uninstaller smoke check failed.' }

# Include spaces and Chinese characters without relying on the PowerShell host's code page.
$portableDir = Join-Path $env:TEMP ("DeskPaw portable " + [char]0x5C0F + [char]0x516B + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $portableDir | Out-Null
Invoke-UpdateSmokeTest -Installer $setup -Directory $portableDir -Mode portable -ExpectedHash $exeHash.Hash
if ((Test-Path $uninstallKey) -or @(Get-ChildItem -LiteralPath $portableDir -Force).Count -ne 1) {
    throw 'Portable update left installation files or uninstall registration behind.'
}
Remove-Item -LiteralPath (Join-Path $portableDir 'DeskPaw.exe')
[System.IO.Directory]::Delete($portableDir)
Write-Host 'Ready: dist/DeskPaw-Setup-x64.exe, dist/DeskPaw.exe, and dist/DeskPaw-Windows-x64.zip'
