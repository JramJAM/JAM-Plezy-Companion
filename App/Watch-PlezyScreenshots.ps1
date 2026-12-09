[CmdletBinding()]
param(
    [string]$ScreenshotFolder,
    [switch]$DryRun,
    [string]$SettingsFile,
    [string]$Device
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$deviceNamePattern = '\A(?=.{1,253}\z)[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*\z'
$screenshotName = '^.+ \[[0-9]+-[0-5][0-9]-[0-5][0-9]\.[0-9]{3}\]\.(jpe?g|png|webp|jxl|avif)$'
$retrySeconds = 15

function Find-PlezyExecutable {
    $installFolders = @(
        (Join-Path $env:LOCALAPPDATA 'Programs\Plezy')
        (Join-Path $env:ProgramFiles 'Plezy')
    )
    foreach ($folder in $installFolders) {
        $path = Join-Path $folder 'plezy.exe'
        if (Test-Path -LiteralPath $path -PathType Leaf) { return $path }
    }

    $startApp = Get-StartApps -Name Plezy -ErrorAction SilentlyContinue |
        Where-Object Name -EQ 'Plezy' | Select-Object -First 1
    if ($startApp.AppID -and (Test-Path -LiteralPath $startApp.AppID -PathType Leaf)) {
        return $startApp.AppID
    }

    $command = Get-Command plezy.exe -CommandType Application -ErrorAction SilentlyContinue |
        Select-Object -First 1
    return $command.Source
}

function Start-PlezyIfNeeded {
    $sessionId = [Diagnostics.Process]::GetCurrentProcess().SessionId
    $running = Get-Process -Name plezy -ErrorAction SilentlyContinue |
        Where-Object SessionId -EQ $sessionId
    if ($running) { return }

    $executable = Find-PlezyExecutable
    if (-not $executable) { throw 'Could not find Plezy. Open it from the Start menu.' }
    Start-Process -FilePath $executable -WorkingDirectory (Split-Path -LiteralPath $executable)
}

function Get-PlezyScreenshotFolder {
    $preferencesFile = Join-Path $env:APPDATA 'com.edde746\Plezy\shared_preferences.json'
    $folder = '~/Pictures'
    if (Test-Path -LiteralPath $preferencesFile -PathType Leaf) {
        $preferences = Get-Content -LiteralPath $preferencesFile -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($null -eq $preferences) { throw "Plezy's preferences could not be read from '$preferencesFile'." }
        $configuredFolders = [ordered]@{}
        foreach ($line in ($preferences.mpv_config_text -split '\r?\n')) {
            if ($line -cmatch '^\s*(screenshot-dir(?:ectory)?)\s*=\s*(.*)$') {
                $key = $Matches[1]
                $value = $Matches[2].Trim()
                if ($value -cmatch '^([''"])(.*)\1$') { $value = $Matches[2] }
                $configuredFolders[$key] = $value
            }
        }
        if ($configuredFolders.Count) { $folder = $configuredFolders.Values | Select-Object -Last 1 }
    }

    if ($folder -match '^~[\\/]') {
        return [IO.Path]::GetFullPath([IO.Path]::Combine($env:USERPROFILE, $folder.Substring(2)))
    }
    if ($folder -match '^(?:[a-z]:[\\/]|[\\/]{2})') {
        return [IO.Path]::GetFullPath($folder)
    }

    $executable = Find-PlezyExecutable
    if (-not $executable) {
        throw 'Set screenshot-dir in Plezy to a full path, or pass -ScreenshotFolder to the watcher.'
    }
    return [IO.Path]::GetFullPath([IO.Path]::Combine((Split-Path -LiteralPath $executable), $folder))
}

function Get-PlezyScreenshots {
    if (-not (Test-Path -LiteralPath $ScreenshotFolder -PathType Container)) { return }
    Get-ChildItem -LiteralPath $ScreenshotFolder -File -Force -Filter '*].*' |
        Where-Object { $_.Name -match $screenshotName -and -not $_.LinkType }
}

function Send-TaildropFile([string]$Path) {
    $processInfo = New-Object System.Diagnostics.ProcessStartInfo
    $processInfo.FileName = $tailscale
    # A Windows filename cannot contain a double quote. Quote the absolute path as one argument.
    $processInfo.Arguments = 'file cp --update-interval=0 "{0}" {1}' -f $Path, $destination
    $processInfo.UseShellExecute = $false
    $processInfo.RedirectStandardOutput = $true
    $processInfo.RedirectStandardError = $true
    $processInfo.CreateNoWindow = $true

    $process = [System.Diagnostics.Process]::Start($processInfo)
    try {
        $output = $process.StandardOutput.ReadToEndAsync()
        $errors = $process.StandardError.ReadToEndAsync()
        if (-not $process.WaitForExit(60000)) {
            if (-not $process.HasExited) { $process.Kill() }
            throw 'Taildrop timed out after 60 seconds.'
        }
        if ($process.ExitCode -ne 0) {
            $details = @($errors.GetAwaiter().GetResult().Trim(), $output.GetAwaiter().GetResult().Trim()) |
                Where-Object { $_ }
            throw ('Taildrop exited with code {0}. {1}' -f $process.ExitCode, ($details -join ' '))
        }
    }
    finally {
        $process.Dispose()
    }
}

if ($Device -notmatch $deviceNamePattern) { throw 'Invalid Tailscale hostname.' }
$destination = "${device}:"

if (-not $DryRun) {
    $tailscaleCommand = Get-Command tailscale.exe -CommandType Application -ErrorAction SilentlyContinue |
        Select-Object -First 1
    $tailscale = if ($tailscaleCommand) { $tailscaleCommand.Source }
        else { Join-Path $env:ProgramFiles 'Tailscale\tailscale.exe' }
    if (-not (Test-Path -LiteralPath $tailscale -PathType Leaf)) {
        throw 'Tailscale CLI was not found. Install Tailscale before starting the watcher.'
    }
}

$mutex = New-Object System.Threading.Mutex($false, 'Local\PlezyScreenshotTaildrop')
$ownsMutex = $false
try {
    try { $ownsMutex = $mutex.WaitOne(0) }
    catch [System.Threading.AbandonedMutexException] { $ownsMutex = $true }
    if (-not $ownsMutex) { throw 'A Plezy screenshot watcher is already running in this Windows session.' }

    if (-not $PSBoundParameters.ContainsKey('ScreenshotFolder')) {
        $ScreenshotFolder = Get-PlezyScreenshotFolder
    }
    if ([string]::IsNullOrWhiteSpace($ScreenshotFolder) -or (Test-Path -LiteralPath $ScreenshotFolder -PathType Leaf)) {
        throw 'The screenshot path must be a directory.'
    }

    $known = @{}
    foreach ($file in Get-PlezyScreenshots) {
        $known[$file.FullName] = $file.CreationTimeUtc
    }
    $pending = @{}
    $deletions = New-Object System.Collections.ArrayList
    if ($SettingsFile -and -not $DryRun) {
        Add-Type -Path (Join-Path $PSScriptRoot 'TailShotsDeletion.cs')
    }

    if (-not $DryRun) {
        try { Start-PlezyIfNeeded }
        catch { Write-Warning "Plezy could not be started. $($_.Exception.Message)" }
    }

    Write-Host "Watching: $ScreenshotFolder"
    Write-Host "Taildrop destination: $device. Skipped $($known.Count) existing screenshot(s). Use Stop watching to finish."
    if ($DryRun) { Write-Host 'Dry run enabled. Screenshots will only be listed.' }

    $stop = [Console]::OpenStandardInput().ReadAsync((New-Object byte[] 1), 0, 1)
    while (-not $stop.Wait(1000)) {
        foreach ($task in $deletions.ToArray()) {
            if ($task.IsCompleted) {
                Write-Host ($task.GetAwaiter().GetResult())
                $deletions.Remove($task)
            }
        }
        try { $files = @(Get-PlezyScreenshots) }
        catch {
            Write-Warning "Could not scan the screenshot folder. Retrying in $retrySeconds seconds. $($_.Exception.Message)"
            if ($stop.Wait($retrySeconds * 1000)) { break }
            continue
        }

        $present = @{}
        foreach ($file in $files) {
            if ($stop.IsCompleted) { break }
            $path = $file.FullName
            $present[$path] = $true
            if (-not $known.ContainsKey($path)) {
                $known[$path] = $file.CreationTimeUtc
                $pending[$path] = @{ Length = -1; Written = $null; RetryAt = [DateTime]::MinValue }
            }

            $capture = $pending[$path]
            if (-not $capture) { continue }
            if ($known[$path] -ne $file.CreationTimeUtc -or
                ($capture.RetryAt -ne [DateTime]::MinValue -and
                 ($capture.Length -ne $file.Length -or $capture.Written -ne $file.LastWriteTimeUtc))) {
                $pending.Remove($path)
                Write-Host "Skipped reused filename '$($file.Name)'. Kept for manual handling."
                continue
            }
            if ($capture.Length -ne $file.Length -or $capture.Written -ne $file.LastWriteTimeUtc) {
                $capture.Length = $file.Length
                $capture.Written = $file.LastWriteTimeUtc
                continue
            }
            if ($file.Length -eq 0 -or [DateTime]::UtcNow -lt $capture.RetryAt) { continue }

            # Hold the file open for shared reads. This prevents changes during Taildrop's read.
            try { $readLock = [IO.File]::Open($path, 'Open', 'Read', 'Read') }
            catch [System.IO.IOException] { continue }
            catch [System.UnauthorizedAccessException] {
                Write-Warning "Could not read '$($file.Name)'. Retrying in $retrySeconds seconds. $($_.Exception.Message)"
                $capture.RetryAt = [DateTime]::UtcNow.AddSeconds($retrySeconds)
                continue
            }

            try {
                $file.Refresh()
                if ($file.CreationTimeUtc -ne $known[$path]) { $pending.Remove($path); continue }
                if ($file.Length -ne $capture.Length -or $file.LastWriteTimeUtc -ne $capture.Written) { continue }

                if ($DryRun) { Write-Host "Would send '$($file.Name)' to $device." }
                else {
                    Send-TaildropFile -Path $path
                    Write-Host "Sent '$($file.Name)' to $device."
                    if ($SettingsFile -and [IO.File]::Exists($SettingsFile)) {
                        try {
                            $settings = [IO.File]::ReadAllText($SettingsFile) | ConvertFrom-Json
                            if ($true -eq $settings.screenshots.delete_after_sending) {
                                [void]$deletions.Add([TailShotsDeletion]::AfterSend($path, $readLock.SafeFileHandle))
                            }
                        }
                        catch { Write-Warning "Screenshot sent; deletion was not scheduled. $_" }
                    }
                }
                $pending.Remove($path)
            }
            catch {
                Write-Warning "Could not send '$($file.Name)' to $device. Retrying in $retrySeconds seconds. $($_.Exception.Message)"
                $capture.RetryAt = [DateTime]::UtcNow.AddSeconds($retrySeconds)
            }
            finally { $readLock.Dispose() }
        }

        # Retain known names for this watcher session, even after auto-deletion.
        foreach ($path in @($pending.Keys)) {
            if (-not $present.ContainsKey($path)) {
                $pending.Remove($path)
            }
        }
    }
}
finally {
    foreach ($task in $deletions) { Write-Host ($task.GetAwaiter().GetResult()) }
    if ($ownsMutex) { $mutex.ReleaseMutex() }
    $mutex.Dispose()
}
