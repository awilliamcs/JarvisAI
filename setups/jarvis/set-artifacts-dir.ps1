<#
.SYNOPSIS
    set-artifacts-dir.ps1 - sets the base directory where Jarvis IA writes the artifacts.

.DESCRIPTION
    Writes the user environment variable JARVIS_ARTIFACTS_DIR. The jarvis-dev skill
    centralizes in it the artifacts of all the projects and microservices, instead of creating
    a .specs/ inside each repository:

        <JARVIS_ARTIFACTS_DIR>/
        └── <Projeto>/                  name of the root folder of the git repository
            ├── state.md, lessons.md, lessons.json
            ├── Constitution/           guidelines.md, business.md, architecture.md, jira/<chave>.md
            ├── Plan/
            │   └── <ID_Task>/          spec.md, clarify.md, context.md, plan.md, tasks.md, validation.md
            └── Resume/
                └── <ID_Task>/          pull-request.md, decisions.md, acceptance_vN/ (Resume stage)

    The directory is created if it does not exist. The project name can be forced per
    project with the JARVIS_PROJECT variable (e.g. in a monorepo).

    Windows: user environment variable (HKCU\Environment).
    Linux/macOS: block "# >>> jarvis-artifacts >>>" in ~/.profile and in the PowerShell profile.

    The variable applies to terminals and editors opened AFTER the setup - restart
    VS Code / Claude Code / the terminal after running it.

.EXAMPLE
    # Interactive: asks for the directory (suggests the current value or ~/jarvis-artifacts)
    pwsh -NoProfile -File setups/jarvis/set-artifacts-dir.ps1

.EXAMPLE
    pwsh -NoProfile -File setups/jarvis/set-artifacts-dir.ps1 -Path D:\jarvis-artifacts

.EXAMPLE
    pwsh -NoProfile -File setups/jarvis/set-artifacts-dir.ps1 -Show      # shows the current value
    pwsh -NoProfile -File setups/jarvis/set-artifacts-dir.ps1 -Remove    # deletes the variable
#>
[CmdletBinding(DefaultParameterSetName = 'Set')]
param(
    [Parameter(ParameterSetName = 'Set', Position = 0)]
    [string]$Path,

    [Parameter(ParameterSetName = 'Show')]
    [switch]$Show,

    [Parameter(ParameterSetName = 'Remove')]
    [switch]$Remove
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$VarName = 'JARVIS_ARTIFACTS_DIR'
$OnWindows = ($PSVersionTable.PSEdition -eq 'Desktop') -or $IsWindows
$MarkerStart = '# >>> jarvis-artifacts >>>'
$MarkerEnd = '# <<< jarvis-artifacts <<<'

function Write-Step([string]$Message) { Write-Host "  $Message" }

function Get-PersistedValue {
    if ($OnWindows) { return [Environment]::GetEnvironmentVariable($VarName, 'User') }
    return [Environment]::GetEnvironmentVariable($VarName)
}

function Set-UnixProfileBlock([string]$File, [string[]]$Lines) {
    $content = if (Test-Path -LiteralPath $File) { [IO.File]::ReadAllText($File) } else { '' }
    $pattern = [regex]::Escape($MarkerStart) + '[\s\S]*?' + [regex]::Escape($MarkerEnd) + '\r?\n?'
    $content = [regex]::Replace($content, $pattern, '')
    if ($Lines.Count -gt 0) {
        if ($content -and -not $content.EndsWith("`n")) { $content += "`n" }
        $content += ($MarkerStart + "`n" + ($Lines -join "`n") + "`n" + $MarkerEnd + "`n")
    }
    $dir = Split-Path -Parent $File
    if ($dir -and -not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
    [IO.File]::WriteAllText($File, $content)
}

function Save-Variable([string]$Value) {
    Set-Item -Path "Env:$VarName" -Value $Value
    if ($OnWindows) {
        [Environment]::SetEnvironmentVariable($VarName, $Value, 'User')
        return
    }
    $sh = "export $VarName='" + ($Value -replace "'", "'\''") + "'"
    $ps = "`$env:$VarName = '" + ($Value -replace "'", "''") + "'"
    Set-UnixProfileBlock (Join-Path $HOME '.profile') @($sh)
    Set-UnixProfileBlock $PROFILE.CurrentUserAllHosts @($ps)
}

function Clear-Variable {
    Remove-Item -Path "Env:$VarName" -ErrorAction SilentlyContinue
    if ($OnWindows) {
        [Environment]::SetEnvironmentVariable($VarName, $null, 'User')
        return
    }
    Set-UnixProfileBlock (Join-Path $HOME '.profile') @()
    Set-UnixProfileBlock $PROFILE.CurrentUserAllHosts @()
}

# ---------------------------------------------------------------------------

Write-Host 'Jarvis IA - base directory of the artifacts'

if ($Show) {
    $v = Get-PersistedValue
    Write-Step "$VarName = $(if ($v) { $v } else { '(empty)' })"
    exit 0
}

if ($Remove) {
    Clear-Variable
    Write-Step "$VarName removed. The files already written were not deleted. Restart the terminal/editor."
    exit 0
}

if (-not $Path) {
    $current = Get-PersistedValue
    $default = if ($current) { $current } else { Join-Path $HOME 'jarvis-artifacts' }
    $answer = Read-Host -Prompt "Base directory of the artifacts [$default]"
    $Path = if ($answer) { $answer } else { $default }
}

$Path = $Path.Trim().Trim('"')
if (-not $Path) {
    [Console]::Error.WriteLine('set-artifacts-dir: give a directory.')
    exit 2
}

try {
    $Path = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Path)
    if (-not (Test-Path -LiteralPath $Path)) {
        New-Item -ItemType Directory -Path $Path -Force | Out-Null
        Write-Step "Directory created: $Path"
    }
    elseif (-not (Test-Path -LiteralPath $Path -PathType Container)) {
        [Console]::Error.WriteLine("set-artifacts-dir: the path exists and is not a directory: $Path")
        exit 2
    }
}
catch {
    [Console]::Error.WriteLine("set-artifacts-dir: could not use the directory '$Path': $($_.Exception.Message)")
    exit 2
}

Save-Variable $Path
Write-Step ("Written: $VarName = $Path" + $(if ($OnWindows) { ' (user environment variable)' } else { ' (~/.profile and PowerShell profile)' }))
Write-Step 'Structure: <base>/<Projeto>/{state.md, lessons.md, Constitution, Plan/<ID_Task>, Resume/<ID_Task>}'
Write-Step 'Restart the terminal and the editor (VS Code / Claude Code) for the skill to see the variable.'
exit 0
