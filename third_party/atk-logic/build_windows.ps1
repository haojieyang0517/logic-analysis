param(
    [string]$MsysRoot = "E:\msys64",
    [string]$DriveLetter = "R",
    [switch]$SkipBuild
)

$ErrorActionPreference = "Stop"
$ProjectRoot = $PSScriptRoot
$WorkspaceRoot = (Resolve-Path (Join-Path $ProjectRoot "..\..")).Path
$DecoderRoot = (Resolve-Path (Join-Path $ProjectRoot "..\atk_libsigrokdecode")).Path
$QtRoot = Join-Path $MsysRoot "ucrt64"
$Bash = Join-Path $MsysRoot "usr\bin\bash.exe"
$QMake = Join-Path $QtRoot "bin\qmake-qt5.exe"
$Make = Join-Path $QtRoot "bin\mingw32-make.exe"
$Gcc = Join-Path $QtRoot "bin\gcc.exe"
$Objdump = Join-Path $QtRoot "bin\objdump.exe"
$OutputDir = Join-Path $ProjectRoot "dist\ATK-Logic-BlackSheep"
$DecoderBuild = Join-Path $DecoderRoot "build-ucrt"
$AppBuild = Join-Path $ProjectRoot "build-ucrt"
$Drive = $DriveLetter.TrimEnd(":")
$OriginalPath = $env:PATH

foreach ($required in @($Bash, $QMake, $Make, $Gcc, $Objdump)) {
    if (!(Test-Path -LiteralPath $required)) {
        throw "Missing build tool: $required"
    }
}

function Assert-LastExitCode([string]$Step) {
    if ($LASTEXITCODE -ne 0) {
        throw "$Step failed with exit code $LASTEXITCODE"
    }
}

try {
    & cmd.exe /d /c "subst ${Drive}: /d" 2>$null | Out-Null
    & subst.exe "${Drive}:" $WorkspaceRoot
    Assert-LastExitCode "subst"

    $MappedProject = "${Drive}:\third_party\atk-logic"
    $MappedDecoder = "${Drive}:\third_party\atk_libsigrokdecode"
    $MsysDecoder = "/$($Drive.ToLower())/third_party/atk_libsigrokdecode"

    if (!$SkipBuild) {
        New-Item -ItemType Directory -Path (Join-Path $DecoderRoot ".tmp"),
            (Join-Path $DecoderRoot ".home") -Force | Out-Null
        $env:CHERE_INVOKING = "1"
        $env:HOME = "$MsysDecoder/.home"
        $env:TMPDIR = "$MsysDecoder/.tmp"
        $env:PATH = "$QtRoot\bin;$MsysRoot\usr\bin;$env:PATH"
        $env:PKG_CONFIG_PATH = "$QtRoot\lib\pkgconfig"
        $env:CC = "x86_64-w64-mingw32-gcc"

        Push-Location $MappedDecoder
        & $Bash --noprofile --norc ./autogen.sh
        Assert-LastExitCode "autoreconf"
        Pop-Location

        if (Test-Path -LiteralPath $DecoderBuild) {
            Remove-Item -LiteralPath $DecoderBuild -Recurse -Force
        }
        New-Item -ItemType Directory -Path $DecoderBuild -Force | Out-Null
        Push-Location "${MappedDecoder}\build-ucrt"
        & $Bash --noprofile --norc ../configure `
            --build=x86_64-pc-msys `
            --host=x86_64-w64-mingw32 `
            --prefix="$MsysDecoder/install-ucrt" `
            --enable-shared --disable-static --disable-irmp
        Assert-LastExitCode "configure atk_libsigrokdecode"
        & $Bash --noprofile --norc -c "make -j4"
        Assert-LastExitCode "build atk_libsigrokdecode"
        Pop-Location

        # qmake and mingw32-make must not see MSYS usr/bin first. Otherwise qmake's
        # generated Windows commands can be executed through sh with rewritten paths.
        $env:PATH = "$QtRoot\bin;$OriginalPath"

        if (Test-Path -LiteralPath $AppBuild) {
            Remove-Item -LiteralPath $AppBuild -Recurse -Force
        }
        New-Item -ItemType Directory -Path $AppBuild -Force | Out-Null
        Push-Location "${MappedProject}\build-ucrt"
        & $QMake ..\ATK-Logic.pro CONFIG+=release
        Assert-LastExitCode "qmake ATK-Logic"
        & $Make -j4 release
        Assert-LastExitCode "build ATK-Logic"
        Pop-Location
    }

    if (Test-Path -LiteralPath $OutputDir) {
        Get-ChildItem -LiteralPath $OutputDir -Force |
            Remove-Item -Recurse -Force
    }
    New-Item -ItemType Directory -Path $OutputDir -Force | Out-Null
    Copy-Item -LiteralPath (Join-Path $AppBuild "release\ATK-Logic.exe") `
        -Destination (Join-Path $OutputDir "ATK-Logic.exe")
    Copy-Item -Path (Join-Path $ProjectRoot "runtime\*") `
        -Destination $OutputDir -Recurse -Force
    Copy-Item -LiteralPath (Join-Path $DecoderBuild ".libs\libsigrokdecode-4.dll") `
        -Destination $OutputDir
    Copy-Item -LiteralPath (Join-Path $QtRoot "bin\libusb-1.0.dll"),
        (Join-Path $QtRoot "bin\libpython3.12.dll") -Destination $OutputDir
    Copy-Item -LiteralPath (Join-Path $QtRoot "share\qt5\qml") `
        -Destination (Join-Path $OutputDir "qml") -Recurse -Force
    Copy-Item -LiteralPath (Join-Path $QtRoot "share\qt5\plugins") `
        -Destination (Join-Path $OutputDir "plugins") -Recurse -Force
    New-Item -ItemType Directory -Path (Join-Path $OutputDir "atk_python"),
        (Join-Path $OutputDir "lib") -Force | Out-Null
    Copy-Item -LiteralPath (Join-Path $QtRoot "lib\python3.12") `
        -Destination (Join-Path $OutputDir "lib\python3.12") -Recurse -Force
    Copy-Item -LiteralPath (Join-Path $ProjectRoot "deploy\qt.conf") `
        -Destination (Join-Path $OutputDir "qt.conf")

    $PlatformPlugin = Join-Path $OutputDir "plugins\platforms\qwindows.dll"
    if (!(Test-Path -LiteralPath $PlatformPlugin)) {
        throw "Qt platform plugin was not deployed: $PlatformPlugin"
    }

    $MappedOutput = "${MappedProject}\dist\ATK-Logic-BlackSheep"
    $queue = New-Object System.Collections.Generic.Queue[string]
    Get-ChildItem -LiteralPath $MappedOutput -Recurse -File |
        Where-Object { $_.Extension -in ".exe", ".dll", ".pyd" } |
        ForEach-Object { $queue.Enqueue($_.FullName) }
    $seen = @{}
    while ($queue.Count -gt 0) {
        $binary = $queue.Dequeue()
        if ($seen.ContainsKey($binary)) { continue }
        $seen[$binary] = $true
        $lines = & $Objdump -p $binary 2>$null
        foreach ($line in $lines) {
            if ([string]$line -notmatch "DLL Name:\s*(.+)$") { continue }
            $name = $matches[1].Trim()
            $target = Join-Path $MappedOutput $name
            if (Test-Path -LiteralPath $target) { continue }
            $source = Join-Path $QtRoot "bin\$name"
            if (Test-Path -LiteralPath $source) {
                Copy-Item -LiteralPath $source -Destination $target
                $queue.Enqueue($target)
            }
        }
    }

    $SmokeExe = Join-Path $MappedOutput "decoder_smoke.exe"
    & $Gcc -std=c99 "-I$MappedDecoder" "${MappedProject}\tools\decoder_smoke.c" `
        "-L${MappedDecoder}\build-ucrt\.libs" -lsigrokdecode -o $SmokeExe
    Assert-LastExitCode "build decoder smoke test"
    Push-Location $MappedOutput
    & .\decoder_smoke.exe $MappedOutput
    Assert-LastExitCode "decoder smoke test"
    Pop-Location
    Remove-Item -LiteralPath $SmokeExe -Force

    $files = Get-ChildItem -LiteralPath $OutputDir -Recurse -File
    $sizeMiB = [math]::Round(($files | Measure-Object Length -Sum).Sum / 1MB, 1)
    Write-Host "Build complete: $OutputDir"
    Write-Host "Files: $($files.Count), Size: $sizeMiB MiB"
}
finally {
    $env:PATH = $OriginalPath
    & cmd.exe /d /c "subst ${Drive}: /d" 2>$null | Out-Null
}
