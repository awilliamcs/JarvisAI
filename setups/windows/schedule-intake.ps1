<#
.SYNOPSIS
  Schedules the intake of jarvis-sdlc on this machine: one Windows task for every company of the configuration.

.DESCRIPTION
  Creates (or replaces) one scheduled task that runs `sdlc_run.py intake --all` every few minutes. Each execution reads
  the configuration file again and works on every company with `sdlc.enabled` and `sdlc.intake.enabled` true: it picks
  the cards that meet a rule of the company (board, assignee and column) and reads the answers, approvals and retries
  written as comments on the cards that stopped. A company added to the file later needs no new task.

  The task runs as the user who creates it, only while that user is logged on: it uses the same login of the LLM tool,
  the same git credentials and the same user environment variables (the tokens) as a terminal. No administrator
  rights are needed. An execution that is still working (a development takes hours) is never overlapped: the next
  ones are skipped until it ends.

  Everything an execution prints goes to a log file (default: %LOCALAPPDATA%\Jarvis\intake\intake.log).

.PARAMETER Minutes
  Interval between executions. Default: 5.

.PARAMETER Config
  Configuration file of Jarvis. Default: the JARVIS_CONFIG variable of the user, else the default places of Jarvis.

.PARAMETER Python
  Python used to run the intake. Default: the `python` found in the PATH.

.PARAMETER JarvisRoot
  Folder of Jarvis IA (the one with `scripts\sdlc_run.py`). Default: the folder this script belongs to.

.PARAMETER Status
  Shows the task (state, last and next execution) and the last lines of the log; changes nothing.

.PARAMETER Remove
  Removes the task. The log stays.

.PARAMETER DryRun
  Runs the intake once, now, in this terminal, with --dry-run: prints what it would do and does nothing.

.PARAMETER Run
  Runs the intake once and writes to the log. It is what the scheduled task calls.

.EXAMPLE
  .\schedule-intake.ps1                 # every 5 minutes
  .\schedule-intake.ps1 -Minutes 10
  .\schedule-intake.ps1 -DryRun         # what would it pick right now?
  .\schedule-intake.ps1 -Status
  .\schedule-intake.ps1 -Remove
#>
[CmdletBinding(DefaultParameterSetName = 'Install')]
param(
    [Parameter(ParameterSetName = 'Install')][ValidateRange(1, 1440)][int]$Minutes = 5,
    [string]$Config = '',
    [string]$Python = '',
    [string]$JarvisRoot = '',
    [string]$TaskName = 'Jarvis SDLC Intake',
    [string]$LogDir = '',
    [Parameter(ParameterSetName = 'Status')][switch]$Status,
    [Parameter(ParameterSetName = 'Remove')][switch]$Remove,
    [Parameter(ParameterSetName = 'DryRun')][switch]$DryRun,
    [Parameter(ParameterSetName = 'Run')][switch]$Run
)

$ErrorActionPreference = 'Stop'
$MaxLogBytes = 5MB

if (-not $JarvisRoot) { $JarvisRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path }
if (-not $LogDir) { $LogDir = Join-Path $env:LOCALAPPDATA 'Jarvis\intake' }
$Script = Join-Path $JarvisRoot 'scripts\sdlc_run.py'
$LogFile = Join-Path $LogDir 'intake.log'

function Resolve-Python {
    if ($Python) { return $Python }
    $found = Get-Command python -ErrorAction SilentlyContinue
    if (-not $found) { throw 'python was not found in the PATH: install it or pass -Python <path of python.exe>.' }
    return $found.Source
}

function Invoke-Intake {
    param([string[]]$Extra)
    if (-not (Test-Path $Script)) { throw "sdlc_run.py was not found in $JarvisRoot\scripts: pass -JarvisRoot <folder of Jarvis IA>." }
    $env:PYTHONUTF8 = '1'
    $env:PYTHONIOENCODING = 'utf-8'
    if ($Config) { $env:JARVIS_CONFIG = (Resolve-Path $Config).Path }
    $arguments = @($Script, 'intake', '--all') + $Extra
    & (Resolve-Python) @arguments
    return $LASTEXITCODE
}

if ($Run) {
    New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
    if ((Test-Path $LogFile) -and ((Get-Item $LogFile).Length -gt $MaxLogBytes)) {
        Move-Item -Force $LogFile ($LogFile + '.1')
    }
    $stamp = Get-Date -Format 'yyyy-MM-dd HH:mm:ss'
    Add-Content -Path $LogFile -Encoding UTF8 -Value "--- $stamp intake"
    $code = 1
    try {
        $ErrorActionPreference = 'Continue'   # what python writes to stderr is a line of the log, not a failure of this script
        Invoke-Intake @() 2>&1 | ForEach-Object {
            if ($_ -is [int]) { $code = $_ } else { Add-Content -Path $LogFile -Encoding UTF8 -Value "$_" }
        }
    }
    catch {
        Add-Content -Path $LogFile -Encoding UTF8 -Value "schedule-intake: $($_.Exception.Message)"
    }
    Add-Content -Path $LogFile -Encoding UTF8 -Value "--- $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') exit=$code"
    exit $code
}

if ($DryRun) {
    $code = Invoke-Intake @('--dry-run')
    exit $code
}

$task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue

if ($Status) {
    if (-not $task) {
        Write-Output "The task '$TaskName' does not exist: run this script with no argument to create it."
        exit 1
    }
    $info = $task | Get-ScheduledTaskInfo
    Write-Output "Task:           $TaskName"
    Write-Output "State:          $($task.State)"
    Write-Output "Last execution: $($info.LastRunTime) (result $($info.LastTaskResult))"
    Write-Output "Next execution: $($info.NextRunTime)"
    Write-Output "Log:            $LogFile"
    if (Test-Path $LogFile) {
        Write-Output ''
        Get-Content -Path $LogFile -Tail 20 -Encoding UTF8
    }
    exit 0
}

if ($Remove) {
    if ($task) {
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
        Write-Output "The task '$TaskName' was removed. The log stays in $LogDir."
    }
    else {
        Write-Output "The task '$TaskName' does not exist: nothing to remove."
    }
    exit 0
}

# -- install (or replace) the task ------------------------------------------- #

$python = Resolve-Python
if (-not (Test-Path $Script)) { throw "sdlc_run.py was not found in $JarvisRoot\scripts: pass -JarvisRoot <folder of Jarvis IA>." }

$call = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$PSCommandPath`" -Run -JarvisRoot `"$JarvisRoot`" -Python `"$python`" -LogDir `"$LogDir`""
if ($Config) { $call += " -Config `"$((Resolve-Path $Config).Path)`"" }

$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $call -WorkingDirectory $JarvisRoot
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes $Minutes)
# IgnoreNew: an execution still working is never overlapped. No time limit: a development takes hours.
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero)
$principal = New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited

Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings -Principal $principal `
    -Description 'Jarvis IA: picks the Jira cards of every configured company and reads the answers written on them.' -Force | Out-Null

Write-Output "The task '$TaskName' runs every $Minutes minute(s), for every company with the intake turned on."
Write-Output "Log:     $LogFile"
Write-Output "Status:  .\schedule-intake.ps1 -Status"
Write-Output "Remove:  .\schedule-intake.ps1 -Remove"
