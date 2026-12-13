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

function Write-WatcherMessage([string]$Message) {
    Write-Host "TailShots: $Message"
}

trap {
    Write-WatcherMessage 'Watcher stopped unexpectedly. Check access to the folder and the application files.'
    exit 1
}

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
        if ($null -eq $preferences) { throw "Plezy's preferences could not be read." }
        $text = $preferences.mpv_config_text
        if ($null -eq $text -and $preferences.mpv_config_entries) {
            $entries = $preferences.mpv_config_entries
            if ($entries -is [string]) { $entries = $entries | ConvertFrom-Json }
            $text = @(foreach ($entry in $entries) {
                if ($null -eq $entry.isEnabled -or $entry.isEnabled -eq $true) {
                    '{0}={1}' -f $entry.key, $entry.value
                }
            }) -join [Environment]::NewLine
        }
        # Match the player's options map. Repeated keys keep their original order.
        $configuredFolders = [ordered]@{}
        foreach ($line in ($text -split '\r?\n')) {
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

function Get-DeletionSettings {
    # Match Python's case-sensitive keys and require this exact watcher configuration.
    $raw = [IO.File]::ReadAllText($SettingsFile)
    if (-not $raw.TrimStart().StartsWith('{')) { return }
    $settings = $raw | ConvertFrom-Json
    if ($settings.PSObject.Properties.Name -cnotcontains 'screenshots') { return }
    $shots = $settings.screenshots
    $fields = $shots.PSObject.Properties.Name
    if ($fields -ccontains 'delete_after_sending' -and
        $fields -ccontains 'host' -and $shots.host -is [string] -and $shots.host -ceq $Device -and
        $fields -ccontains 'folder' -and $shots.folder -is [string] -and $shots.folder -ceq $requestedFolder) {
        return $shots
    }
}

function Get-PlezyScreenshots {
    if (-not (Test-Path -LiteralPath $ScreenshotFolder -PathType Container)) {
        throw 'The screenshot folder is not available.'
    }
    Get-ChildItem -LiteralPath $ScreenshotFolder -File -Force -Filter '*].*' |
        Where-Object { $_.Name -match $screenshotName -and -not $_.LinkType -and
                       -not ($_.Attributes -band [IO.FileAttributes]::ReparsePoint) }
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
        # Drain both streams without retaining file paths or device details.
        $output = $process.StandardOutput.BaseStream.CopyToAsync([IO.Stream]::Null)
        $errors = $process.StandardError.BaseStream.CopyToAsync([IO.Stream]::Null)
        if (-not $process.WaitForExit(60000)) {
            try { if (-not $process.HasExited) { $process.Kill() } }
            finally { throw [System.TimeoutException]::new('Taildrop timed out after 60 seconds.') }
        }
        if ($process.ExitCode -ne 0) {
            throw 'Taildrop failed.'
        }
    }
    finally {
        $process.Dispose()
    }
}

if ($Device -notmatch $deviceNamePattern) {
    Write-WatcherMessage 'Enter a valid Tailscale hostname.'
    exit 1
}
$destination = "${device}:"
$requestedFolder = $ScreenshotFolder

if (-not $DryRun) {
    $tailscaleCommand = Get-Command tailscale.exe -CommandType Application -ErrorAction SilentlyContinue |
        Select-Object -First 1
    $tailscale = if ($tailscaleCommand) { $tailscaleCommand.Source }
        else { Join-Path $env:ProgramFiles 'Tailscale\tailscale.exe' }
    if (-not (Test-Path -LiteralPath $tailscale -PathType Leaf)) {
        Write-WatcherMessage 'Tailscale CLI was not found. Install Tailscale before starting the watcher.'
        exit 1
    }
}

$mutexName = 'Local\PlezyScreenshotTaildrop'
if ($DryRun) { $mutexName += 'Preview' }
$mutex = New-Object System.Threading.Mutex($false, $mutexName)
$ownsMutex = $false
try {
    try { $ownsMutex = $mutex.WaitOne(0) }
    catch [System.Threading.AbandonedMutexException] { $ownsMutex = $true }
    if (-not $ownsMutex) {
        Write-WatcherMessage 'A screenshot watcher is already running in this Windows session.'
        exit 1
    }

    $stop = [Console]::OpenStandardInput().ReadAsync((New-Object byte[] 1), 0, 1)
    if (-not $PSBoundParameters.ContainsKey('ScreenshotFolder')) {
        try { $ScreenshotFolder = Get-PlezyScreenshotFolder }
        catch {
            Write-WatcherMessage 'Could not read the Plezy screenshot folder. Choose a folder with Browse.'
            exit 1
        }
    }
    if ($ScreenshotFolder -notmatch '^(?:[a-z]:[\\/]|[\\/]{2})' -or
        (Test-Path -LiteralPath $ScreenshotFolder -PathType Leaf)) {
        Write-WatcherMessage 'Choose a screenshot folder using its full path.'
        exit 1
    }

    $known = @{}
    $needsBaseline = $true
    $pending = @{}
    $deletions = New-Object System.Collections.ArrayList
    if ($SettingsFile -and -not $DryRun) {
        Add-Type -LiteralPath (Join-Path $PSScriptRoot 'TailShotsDeletion.cs')
    }

    if (-not $DryRun -and -not $stop.IsCompleted) {
        try { Start-PlezyIfNeeded }
        catch { Write-WatcherMessage 'Plezy could not be started. Open it from the Start menu.' }
    }

    while (-not $stop.IsCompleted) {
        foreach ($task in $deletions.ToArray()) {
            if ($task.IsCompleted) {
                Write-WatcherMessage ($task.GetAwaiter().GetResult())
                $deletions.Remove($task)
            }
        }
        try { $files = @(Get-PlezyScreenshots) }
        catch {
            $needsBaseline = $true
            Write-WatcherMessage "Waiting for folder access. Retrying in $retrySeconds seconds."
            if ($stop.Wait($retrySeconds * 1000)) { break }
            continue
        }
        if ($needsBaseline) {
            # A disconnected drive can return with an unrelated backlog. Never send that backlog.
            $pending.Clear()
            foreach ($file in $files) { $known[$file.FullName] = $file.CreationTimeUtc }
            $needsBaseline = $false
            $mode = if ($DryRun) { 'Dry run only.' } else { 'Sending enabled.' }
            Write-WatcherMessage "Watching for new screenshots. $mode"
            Write-WatcherMessage "Skipped $($files.Count) existing screenshot(s). Use Stop watching to finish."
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
                Write-WatcherMessage 'Skipped reused filename. Kept for manual handling.'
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
                Write-WatcherMessage "Cannot read a screenshot. Retrying in $retrySeconds seconds."
                $capture.RetryAt = [DateTime]::UtcNow.AddSeconds($retrySeconds)
                continue
            }

            try {
                $file.Refresh()
                if ($stop.IsCompleted) { break }
                if ($file.CreationTimeUtc -ne $known[$path] -or $file.LinkType -or
                    ($file.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
                    $pending.Remove($path)
                    continue
                }
                if ($file.Length -ne $capture.Length -or $file.LastWriteTimeUtc -ne $capture.Written) { continue }

                if ($DryRun) {
                    $pending.Remove($path)
                    Write-WatcherMessage "Would send '$($file.Name)'."
                }
                else {
                    Send-TaildropFile -Path $path
                    $pending.Remove($path)
                    Write-WatcherMessage 'Screenshot sent.'
                    if ($SettingsFile -and [IO.File]::Exists($SettingsFile)) {
                        try {
                            $shots = Get-DeletionSettings
                            if ($shots) {
                                $task = [TailShotsDeletion]::AfterSend(
                                    $path, $readLock.SafeFileHandle, $shots.delete_after_sending)
                                if ($task) { [void]$deletions.Add($task) }
                            }
                        }
                        catch { Write-WatcherMessage 'Screenshot sent. Could not verify deletion settings. File kept.' }
                    }
                }
            }
            catch [System.TimeoutException] {
                $pending.Remove($path)
                Write-WatcherMessage 'Transfer timed out. File kept. Check delivery before trying again manually.'
            }
            catch {
                Write-WatcherMessage "Transfer failed. Check Tailscale and the receiving device. Retrying in $retrySeconds seconds."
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
        if ($stop.Wait(1000)) { break }
    }
}
finally {
    foreach ($task in $deletions) { Write-WatcherMessage ($task.GetAwaiter().GetResult()) }
    if ($ownsMutex) { $mutex.ReleaseMutex() }
    $mutex.Dispose()
}
