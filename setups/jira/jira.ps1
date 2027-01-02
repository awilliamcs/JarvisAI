<#
.SYNOPSIS
    jira.ps1 - client of the Jira REST API (Cloud v3 and Server / Data Center v2) used by the Jarvis IA agents.

.DESCRIPTION
    Authenticates with the credentials of the chosen COMPANY, read from the companies[] block of the
    Jarvis IA configuration file (written by setups/setup.py): email + API token (Basic) on Jira Cloud,
    a personal access token (Bearer) on Jira Server / Data Center (user + password with auth = basic).

    The deployment and API version follow the same rules as scripts/atlassian_compat.py, and share its
    cache (~/.jarvis/cache/atlassian.json, or JARVIS_ATLASSIAN_CACHE; no secret in it):
      override of the company (jira.deployment, jira.jira_api, jira.auth) > a *.atlassian.net host is
      Cloud (REST v3, ADF texts, search by /search/jql) > the cache (24 h) > GET /rest/api/2/serverInfo
      (Server / Data Center: REST v2, texts in wiki markup, search by /search). A route that answers
      404 (not a "not found" of a resource) or 410 makes the client detect again and retry once.

        -Company <id>        company (or the JARVIS_COMPANY environment variable)
        -Config <caminho>    configuration file; default: JARVIS_CONFIG (the usage file) and
                             ~/.jarvis/config.json, the first that exists
        JIRA_API_TOKEN_<ID>  token of the company when it is not in the file (store_token = false);
                             <ID> = id in uppercase, with anything that is not a letter/digit replaced by "_"

    Without -Company: uses the only configured company; with several, it requires -Company (code 2).

    The output is always JSON in UTF-8 (easy to read by agents and scripts). Texts in
    Atlassian Document Format (description, comments) are converted to plain
    text on read, and plain text/Markdown is converted to ADF (v3) or wiki markup (v2) on write.
    Compatible with Windows PowerShell 5.1 and PowerShell 7+.

.EXAMPLE
    pwsh -NoProfile -File jira.ps1 config -Company acme          # company, URL, email and source of the token (masked)
    pwsh -NoProfile -File jira.ps1 myself -Company acme
    pwsh -NoProfile -File jira.ps1 get NN-1234 -Company acme
    pwsh -NoProfile -File jira.ps1 get NN-1234                   # only with one configured company (or JARVIS_COMPANY)
    pwsh -NoProfile -File jira.ps1 get NN-1234 -Raw
    pwsh -NoProfile -File jira.ps1 comments NN-1234
    pwsh -NoProfile -File jira.ps1 search -Jql "project = NN AND status = 'To Do'" -Max 20
    pwsh -NoProfile -File jira.ps1 comment NN-1234 -Body "Refinamento concluído."
    pwsh -NoProfile -File jira.ps1 comment NN-1234 -BodyFile <artefatos>/Constitution/jira/NN-1234-comentario.md
    pwsh -NoProfile -File jira.ps1 transitions NN-1234
    pwsh -NoProfile -File jira.ps1 transition NN-1234 -To "Em andamento"
    pwsh -NoProfile -File jira.ps1 create -Project NN -Type Story -Summary "Exportar pedidos" -DescriptionFile story.md -Labels csv,financeiro
    pwsh -NoProfile -File jira.ps1 update NN-1234 -Summary "Novo título" -Labels csv
    pwsh -NoProfile -File jira.ps1 update NN-1234 -FieldsJson '{"customfield_10016": 5}'
    pwsh -NoProfile -File jira.ps1 create -Project NN -Type Task -Summary "Tarefa" -Epic NN-10
    pwsh -NoProfile -File jira.ps1 caps -Company acme            # deployment, REST version, search and auth in use
    pwsh -NoProfile -File jira.ps1 caps -Company acme -Refresh   # detect again (ignores the cache and the host rule)

    Exit codes: 0 ok, 1 Jira API error, 2 usage or configuration error.
#>
[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [ValidateSet('help', 'config', 'caps', 'myself', 'get', 'comments', 'comment', 'search', 'transitions', 'transition', 'create', 'update')]
    [string]$Command = 'help',

    [Parameter(Position = 1)]
    [string]$Key,

    [string]$Company,
    [string]$Config,

    [string]$Body,
    [string]$BodyFile,
    [string]$Jql,
    [int]$Max = 50,
    [string]$To,
    [string]$Project,
    [string]$Type = 'Story',
    [string]$Summary,
    [string]$Description,
    [string]$DescriptionFile,
    [string[]]$Labels,
    [string]$Parent,
    [string]$Epic,
    [string]$FieldsJson,
    [switch]$Refresh,
    [switch]$Raw
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
# Windows PowerShell 5.1 does not negotiate TLS 1.2 by default.
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

function Fail([string]$Message, [int]$Code = 2) {
    [Console]::Error.WriteLine("jira: $Message")
    exit $Code
}

# ---------------------------------------------------------------------------
# Configuration: company (companies[] of the configuration file)
# ---------------------------------------------------------------------------

$script:JiraCfg = $null

function Get-ConfigPath {
    $cands = @()
    if ($Config) { $cands += $Config }
    if ($env:JARVIS_CONFIG) { $cands += $env:JARVIS_CONFIG }
    $cands += (Join-Path $HOME (Join-Path '.jarvis' 'config.json'))
    foreach ($c in $cands) {
        if ($c -and (Test-Path -LiteralPath $c -PathType Leaf)) { return (Resolve-Path -LiteralPath $c).Path }
    }
    if ($Config) { Fail "configuration file not found: $Config" }
    return $null
}

function Get-TokenEnvName([string]$Id) {
    return 'JIRA_API_TOKEN_' + ($Id.ToUpperInvariant() -replace '[^A-Z0-9]', '_')
}

function Get-Choice($Block, [string]$Name, [string[]]$Options) {
    # Compatibility override of the company (null, empty or 'auto' = detected).
    if (-not $Block -or -not $Block.PSObject.Properties[$Name] -or $null -eq $Block.$Name) { return 'auto' }
    $v = ([string]$Block.$Name).Trim().ToLowerInvariant()
    if ($v -in @('data center', 'datacenter', 'data-center', 'dc')) { $v = 'server' }
    if ($Name -eq 'jira_api') { $v = $v.TrimStart('v') }
    if ($Options -contains $v) { return $v }
    return 'auto'
}

function Test-CloudHost([string]$Url) {
    try { $h = ([Uri]$Url).Host.ToLowerInvariant() } catch { return $false }
    return ($h -match '(^|\.)(atlassian\.net|jira\.com|jira-dev\.com|atlassian-us-gov-mod\.net|atlassian-us-gov\.net)$')
}

function Test-NeedsEmail($Company) {
    # Basic auth (Cloud: e-mail + API token) needs the e-mail; a personal access token (Bearer) does not.
    if ($Company.Auth -ne 'auto') { return ($Company.Auth -eq 'basic') }
    if ($Company.Deployment -eq 'server') { return $false }
    if ($Company.Deployment -eq 'cloud') { return $true }
    return (Test-CloudHost $Company.BaseUrl)
}

function Read-Companies([string]$Path) {
    try { $json = Get-Content -LiteralPath $Path -Raw -Encoding UTF8 | ConvertFrom-Json }
    catch { Fail "invalid configuration file ($Path): $($_.Exception.Message)" }
    $list = @()
    if ($json.PSObject.Properties['companies'] -and $json.companies) {
        foreach ($c in @($json.companies)) {
            if (-not $c -or -not $c.PSObject.Properties['id'] -or -not $c.id) { continue }
            $j = if ($c.PSObject.Properties['jira'] -and $c.jira) { $c.jira } else { $null }
            $list += [pscustomobject]@{
                Id        = [string]$c.id
                Name      = $(if ($c.PSObject.Properties['name'] -and $c.name) { [string]$c.name } else { [string]$c.id })
                Group     = $(if ($c.PSObject.Properties['group'] -and $c.group) { [string]$c.group } else { '' })
                BaseUrl   = $(if ($j -and $j.PSObject.Properties['base_url'] -and $j.base_url) { ([string]$j.base_url).TrimEnd('/') } else { '' })
                Email     = $(if ($j -and $j.PSObject.Properties['email'] -and $j.email) { [string]$j.email } else { '' })
                FileToken = $(if ($j -and $j.PSObject.Properties['token'] -and $j.token) { [string]$j.token } else { '' })
                Enabled   = -not ($j -and $j.PSObject.Properties['enabled'] -and $j.enabled -eq $false)
                Deployment = $(Get-Choice $j 'deployment' @('cloud', 'server'))
                JiraApi   = $(Get-Choice $j 'jira_api' @('3', '2'))
                Auth      = $(Get-Choice $j 'auth' @('basic', 'bearer'))
            }
        }
    }
    return $list
}

function Get-JiraConfig {
    if ($script:JiraCfg) { return $script:JiraCfg }
    $wanted = if ($Company) { $Company } else { $env:JARVIS_COMPANY }
    $companies = @()
    $path = Get-ConfigPath
    if ($path) { $companies = @(Read-Companies $path) }
    $ids = ($companies | ForEach-Object { $_.Id }) -join ', '

    $chosen = $null
    if ($wanted) {
        $chosen = $companies | Where-Object { $_.Id -ieq $wanted -or $_.Name -ieq $wanted } | Select-Object -First 1
        if (-not $chosen) {
            if ($companies.Count -eq 0) { Fail "company '$wanted' given, but no company configured$(if ($path) { " in $path" }). Run: python setups/setup.py --company $wanted --jira-base-url <url> --jira-email <e-mail>" }
            Fail "company '$wanted' not found in $path. Options: $ids"
        }
    }
    elseif ($companies.Count -eq 1) { $chosen = $companies[0] }
    elseif ($companies.Count -gt 1) { Fail "several companies configured in $path ($ids): pass -Company <id> or set JARVIS_COMPANY." }

    if ($chosen) {
        if (-not $chosen.Enabled) { Fail "Jira disabled for the company '$($chosen.Id)'. Re-enable with: python setups/setup.py --enable jira --company $($chosen.Id)" }
        $envName = Get-TokenEnvName $chosen.Id
        $token = $chosen.FileToken; $source = 'file'
        if (-not $token) { $token = [Environment]::GetEnvironmentVariable($envName); $source = "variable $envName" }
        $missing = @()
        if (-not $chosen.BaseUrl) { $missing += 'jira.base_url' }
        if (-not $chosen.Email -and (Test-NeedsEmail $chosen)) { $missing += 'jira.email' }
        if (-not $token) { $missing += "jira.token (or the variable $envName)" }
        if ($missing.Count -gt 0) { Fail ("company '$($chosen.Id)' with incomplete Jira: " + ($missing -join ', ') + ". Run: python setups/setup.py --company $($chosen.Id)") }
        $cfg = @{ Company = $chosen.Id; Name = $chosen.Name; BaseUrl = $chosen.BaseUrl; Email = $chosen.Email; Token = $token; TokenSource = $source; Config = $path
                  Deployment = $chosen.Deployment; JiraApi = $chosen.JiraApi; Auth = $chosen.Auth }
    }
    else {
        Fail ("no company configured" + $(if ($path) { " in $path" } else { ' (configuration file not found)' }) + ". Run `python setups/setup.py` (Jira per company) and restart the terminal/editor.")
    }
    $script:JiraCfg = $cfg
    return $cfg
}

function Protect-Token([string]$Value) {
    if (-not $Value) { return '(empty)' }
    if ($Value.Length -le 8) { return '********' }
    return $Value.Substring(0, 4) + '...' + $Value.Substring($Value.Length - 4) + " ($($Value.Length) characters)"
}

# ---------------------------------------------------------------------------
# Capabilities: deployment, REST version, search route and authentication (atlassian_compat.py rules)
# ---------------------------------------------------------------------------

$script:Caps = $null
$script:CacheTtl = 24 * 3600

function Get-CachePath {
    if ($env:JARVIS_ATLASSIAN_CACHE) { return $env:JARVIS_ATLASSIAN_CACHE }
    return (Join-Path $HOME (Join-Path '.jarvis' (Join-Path 'cache' 'atlassian.json')))
}

function Get-CacheKey([string]$BaseUrl) { return 'jira|' + $BaseUrl.TrimEnd('/').ToLowerInvariant() }

function Read-CapsCache([string]$BaseUrl) {
    $path = Get-CachePath
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { return $null }
    try { $data = Get-Content -LiteralPath $path -Raw -Encoding UTF8 | ConvertFrom-Json } catch { return $null }
    if (-not $data -or -not $data.PSObject.Properties['entries']) { return $null }
    $key = Get-CacheKey $BaseUrl
    $entry = $data.entries.PSObject.Properties[$key]
    if (-not $entry) { return $null }
    $now = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
    if (($now - [double]$entry.Value.at) -gt $script:CacheTtl) { return $null }
    return $entry.Value
}

function Write-CapsCache([string]$BaseUrl, [hashtable]$Learned) {
    # Best effort, and never a secret: only deployment, api, search, auth kind and version.
    $path = Get-CachePath
    try {
        $data = $null
        if (Test-Path -LiteralPath $path -PathType Leaf) { $data = Get-Content -LiteralPath $path -Raw -Encoding UTF8 | ConvertFrom-Json }
        if (-not $data) { $data = [pscustomobject]@{ version = 1; entries = [pscustomobject]@{} } }
        if (-not $data.PSObject.Properties['entries']) { $data | Add-Member -NotePropertyName entries -NotePropertyValue ([pscustomobject]@{}) }
        $key = Get-CacheKey $BaseUrl
        $entry = [ordered]@{}
        $old = $data.entries.PSObject.Properties[$key]
        if ($old) { foreach ($p in $old.Value.PSObject.Properties) { $entry[$p.Name] = $p.Value } }
        foreach ($k in $Learned.Keys) { if ($k -in @('deployment', 'api', 'search', 'auth', 'version', 'source')) { $entry[$k] = $Learned[$k] } }
        $entry['at'] = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
        $data.entries | Add-Member -NotePropertyName $key -NotePropertyValue ([pscustomobject]$entry) -Force
        $dir = Split-Path -Parent $path
        if ($dir -and -not (Test-Path -LiteralPath $dir)) { [void](New-Item -ItemType Directory -Path $dir -Force) }
        [System.IO.File]::WriteAllText($path, ($data | ConvertTo-Json -Depth 10), (New-Object System.Text.UTF8Encoding($false)))
    }
    catch { }
}

function Get-AuthHeader([string]$Kind) {
    $cfg = Get-JiraConfig
    if ($Kind -eq 'bearer') { return "Bearer $($cfg.Token)" }
    return 'Basic ' + [Convert]::ToBase64String([System.Text.Encoding]::UTF8.GetBytes("$($cfg.Email):$($cfg.Token)"))
}

function Invoke-ServerInfo {
    # GET /rest/api/2/serverInfo: anonymous first, with the credentials when the site asks for them.
    $cfg = Get-JiraConfig
    $kind = if ($cfg.Auth -ne 'auto') { $cfg.Auth } elseif ($cfg.Email -and (Test-CloudHost $cfg.BaseUrl)) { 'basic' } else { 'bearer' }
    foreach ($headers in @(@{ Accept = 'application/json' }, @{ Accept = 'application/json'; Authorization = (Get-AuthHeader $kind) })) {
        try {
            $r = Invoke-WebRequest -Method GET -Uri "$($cfg.BaseUrl)/rest/api/2/serverInfo" -Headers $headers -UseBasicParsing
            $stream = $r.RawContentStream; $stream.Position = 0
            $info = (New-Object System.IO.StreamReader($stream, [System.Text.Encoding]::UTF8)).ReadToEnd() | ConvertFrom-Json
            if ($info.deploymentType) {
                return @{ deployment = $(if ($info.deploymentType -eq 'Cloud') { 'cloud' } else { 'server' }); version = @($info.versionNumbers) }
            }
            Fail "could not detect the Jira of $($cfg.BaseUrl) (serverInfo without deploymentType: is it a Jira site?)" 1
        }
        catch {
            $status = $null
            if ($_.Exception.Response) { $status = [int]$_.Exception.Response.StatusCode }
            if ($status -in @(401, 403)) { continue }
            Fail "could not detect the Jira of $($cfg.BaseUrl) (serverInfo: $(if ($status) { "HTTP $status" } else { $_.Exception.Message }))" 1
        }
    }
    Fail "could not detect the Jira of $($cfg.BaseUrl) (serverInfo refused the credentials of the company)" 1
}

function Get-JiraCaps([switch]$Force) {
    if ($script:Caps -and -not $Force) { return $script:Caps }
    $cfg = Get-JiraConfig
    $detected = $null; $source = $null
    if ($cfg.Deployment -ne 'auto') {
        $detected = @{ deployment = $cfg.Deployment }; $source = 'override'
        $cached = if ($Force) { $null } else { Read-CapsCache $cfg.BaseUrl }
        if ($cached -and $cached.deployment -eq $cfg.Deployment) { foreach ($p in $cached.PSObject.Properties) { $detected[$p.Name] = $p.Value } }
    }
    elseif (-not $Force -and (Test-CloudHost $cfg.BaseUrl)) {
        $detected = @{ deployment = 'cloud' }; $source = 'host'
        $cached = Read-CapsCache $cfg.BaseUrl
        if ($cached -and $cached.deployment -eq 'cloud') { foreach ($p in $cached.PSObject.Properties) { $detected[$p.Name] = $p.Value } }
    }
    elseif (-not $Force) {
        $cached = Read-CapsCache $cfg.BaseUrl
        if ($cached) { $detected = @{}; foreach ($p in $cached.PSObject.Properties) { $detected[$p.Name] = $p.Value }; $source = 'cache' }
    }
    if (-not $detected) {
        $detected = Invoke-ServerInfo
        $detected.search = $(if ($detected.deployment -eq 'cloud') { 'jql' } else { 'legacy' })
        $source = 'probe'
        Write-CapsCache $cfg.BaseUrl @{ deployment = $detected.deployment; version = $detected.version; search = $detected.search; source = 'probe' }
    }
    $cloud = $detected.deployment -eq 'cloud'
    $api = if ($cfg.JiraApi -ne 'auto') { $cfg.JiraApi } elseif ($detected.api) { [string]$detected.api } elseif ($cloud) { '3' } else { '2' }
    $search = if ($detected.search) { $detected.search } else { 'jql' }
    if (-not $cloud -or $api -ne '3') { $search = 'legacy' }
    $auth = if ($cfg.Auth -ne 'auto') { $cfg.Auth } elseif ($detected.auth) { $detected.auth } elseif ($cloud) { 'basic' } else { 'bearer' }
    $script:Caps = @{ deployment = $detected.deployment; api = $api; search = $search; auth = $auth; version = @($detected.version); source = $source }
    return $script:Caps
}

function Test-RouteGone([int]$Status, [string]$Body) {
    # 410 always; 404 when the body is not a JSON error of the API (an HTML page or "null for uri").
    if ($Status -eq 410) { return $true }
    if ($Status -ne 404 -or -not $Body -or -not $Body.Trim()) { return $false }
    if ($Body -match 'null for uri') { return $true }
    try { $j = $Body | ConvertFrom-Json } catch { return $true }
    if ($j -is [pscustomobject]) {
        foreach ($k in 'errorMessages', 'errors', 'message', 'statusCode') { if ($j.PSObject.Properties[$k] -and $j.$k) { return $false } }
        return $true
    }
    return $false
}

function Invoke-Jira([string]$Method, [string]$Path, $Payload = $null) {
    # $Path may start with {api}: it becomes /rest/api/3 or /rest/api/2 (the version of the company's Jira).
    $cfg = Get-JiraConfig
    for ($attempt = 1; $attempt -le 2; $attempt++) {
        $caps = Get-JiraCaps
        $resolved = $Path.Replace('{api}', "/rest/api/$($caps.api)")
        $params = @{
            Method      = $Method
            Uri         = "$($cfg.BaseUrl)$resolved"
            Headers     = @{ Authorization = (Get-AuthHeader $caps.auth); Accept = 'application/json' }
            ContentType = 'application/json; charset=utf-8'
            UseBasicParsing = $true
        }
        if ($null -ne $Payload) {
            $json = $Payload | ConvertTo-Json -Depth 30 -Compress
            $params.Body = [System.Text.Encoding]::UTF8.GetBytes($json)
        }
        try {
            $resp = Invoke-WebRequest @params
            break
        }
        catch {
            $status = $null
            if ($_.Exception.Response) { $status = [int]$_.Exception.Response.StatusCode }
            $detail = $_.ErrorDetails.Message
            if (-not $detail) { $detail = $_.Exception.Message }
            if ($status -eq 401 -and $attempt -eq 1 -and $caps.auth -eq 'bearer' -and $cfg.Email -and $cfg.Auth -eq 'auto') {
                # a self-hosted Jira that takes user + password (Basic) instead of a personal access token
                $script:Caps.auth = 'basic'
                Write-CapsCache $cfg.BaseUrl @{ deployment = $caps.deployment; auth = 'basic' }
                continue
            }
            if ($resolved.StartsWith('/rest/api/') -and (Test-RouteGone $status $detail)) {
                throw ("JARVIS_ROUTE_GONE|HTTP $status $Method $resolved")
            }
            $hint = switch ($status) {
                401 { ' (invalid email, user or token for this company - run python setups/setup.py --company <id> again)' }
                403 { ' (no permission for this operation)' }
                404 { ' (issue/resource not found or no read permission)' }
                default { '' }
            }
            Fail ("HTTP $status $Method $resolved$hint`n$detail") 1
        }
    }
    # Decodes as UTF-8 regardless of the charset reported (avoids corrupted accents on 5.1).
    $stream = $resp.RawContentStream
    if (-not $stream -or $stream.Length -eq 0) { return $null }
    $stream.Position = 0
    $text = (New-Object System.IO.StreamReader($stream, [System.Text.Encoding]::UTF8)).ReadToEnd()
    if (-not $text.Trim()) { return $null }
    return $text | ConvertFrom-Json
}

function Update-CapsAfterRouteGone {
    # True when a fresh detection changed the deployment or the REST version (the command is worth a retry).
    $cfg = Get-JiraConfig
    if ($cfg.Deployment -ne 'auto' -and $cfg.JiraApi -ne 'auto') { return $false }
    $before = "$($script:Caps.deployment)/$($script:Caps.api)"
    [void](Get-JiraCaps -Force)
    return ("$($script:Caps.deployment)/$($script:Caps.api)" -ne $before)
}

function Out-Json($Value) {
    if ($null -eq $Value) { $Value = @{ ok = $true } }
    [Console]::Out.WriteLine(($Value | ConvertTo-Json -Depth 30))
}

# ---------------------------------------------------------------------------
# Atlassian Document Format <-> text
# ---------------------------------------------------------------------------

function ConvertFrom-Adf($Node, [string]$Indent = '') {
    if ($null -eq $Node) { return '' }
    if ($Node -is [string]) { return $Node }
    $children = @()
    if ($Node.PSObject.Properties['content'] -and $Node.content) { $children = @($Node.content) }
    $inner = { param($list, $ind) ($list | ForEach-Object { ConvertFrom-Adf $_ $ind }) -join '' }

    switch ($Node.type) {
        'doc' { return ((& $inner $children $Indent).TrimEnd() + "`n") }
        'text' { return $Node.text }
        'hardBreak' { return "`n" }
        'paragraph' { return (& $inner $children $Indent) + "`n`n" }
        'heading' { return ('#' * [int]$Node.attrs.level) + ' ' + (& $inner $children $Indent) + "`n`n" }
        'blockquote' {
            $q = (& $inner $children $Indent).TrimEnd()
            return ((($q -split "`n") | ForEach-Object { "> $_" }) -join "`n") + "`n`n"
        }
        'codeBlock' { return "``````$($Node.attrs.language)`n" + (& $inner $children $Indent) + "`n```````n`n" }
        'rule' { return "---`n`n" }
        'bulletList' { return (($children | ForEach-Object { $Indent + '- ' + (ConvertFrom-Adf $_ ($Indent + '  ')).Trim() }) -join "`n") + "`n`n" }
        'orderedList' {
            $i = 0
            return (($children | ForEach-Object { $i++; $Indent + "$i. " + (ConvertFrom-Adf $_ ($Indent + '   ')).Trim() }) -join "`n") + "`n`n"
        }
        'taskList' { return (($children | ForEach-Object { ConvertFrom-Adf $_ $Indent }) -join "`n") + "`n`n" }
        'taskItem' {
            $mark = if ($Node.attrs.state -eq 'DONE') { '[x]' } else { '[ ]' }
            return $Indent + "- $mark " + (& $inner $children $Indent).Trim()
        }
        'listItem' { return ((& $inner $children $Indent).TrimEnd() -replace "`n`n", "`n") }
        'mention' { return [string]$Node.attrs.text }
        'emoji' { return [string]$Node.attrs.shortName }
        'inlineCard' { return [string]$Node.attrs.url }
        'blockCard' { return [string]$Node.attrs.url + "`n`n" }
        'status' { return "[$($Node.attrs.text)]" }
        'date' { return ([DateTimeOffset]::FromUnixTimeMilliseconds([int64]$Node.attrs.timestamp).ToString('yyyy-MM-dd')) }
        'table' { return (($children | ForEach-Object { ConvertFrom-Adf $_ $Indent }) -join "`n") + "`n`n" }
        'tableRow' { return '| ' + (($children | ForEach-Object { (ConvertFrom-Adf $_ $Indent).Trim() -replace "`n", ' ' }) -join ' | ') + ' |' }
        default { return (& $inner $children $Indent) }
    }
}

function ConvertTo-Adf([string]$Text) {
    # Converts plain text/markdown to ADF: headings (#), lists (- / *), numbered
    # lists (1.), code blocks (```) and paragraphs with line breaks.
    $content = New-Object System.Collections.ArrayList
    $lines = ($Text -replace "`r", '') -split "`n"
    $para = New-Object System.Collections.ArrayList
    $list = $null; $listType = $null
    $inCode = $false; $code = New-Object System.Collections.ArrayList; $lang = ''

    $flushPara = {
        if ($para.Count -gt 0) {
            $nodes = New-Object System.Collections.ArrayList
            for ($i = 0; $i -lt $para.Count; $i++) {
                if ($i -gt 0) { [void]$nodes.Add(@{ type = 'hardBreak' }) }
                if ($para[$i]) { [void]$nodes.Add(@{ type = 'text'; text = $para[$i] }) }
            }
            [void]$content.Add(@{ type = 'paragraph'; content = @($nodes) })
            $para.Clear()
        }
    }
    $flushList = {
        if ($null -ne $list) {
            [void]$content.Add(@{ type = $listType; content = @($list) })
            Set-Variable -Name list -Value $null -Scope 1
            Set-Variable -Name listType -Value $null -Scope 1
        }
    }
    $item = { param($t) @{ type = 'listItem'; content = @(@{ type = 'paragraph'; content = @(@{ type = 'text'; text = $t }) }) } }

    foreach ($ln in $lines) {
        if ($inCode) {
            if ($ln -match '^\s*```') {
                $node = @{ type = 'codeBlock'; content = @(@{ type = 'text'; text = ($code -join "`n") }) }
                if ($lang) { $node.attrs = @{ language = $lang } }
                [void]$content.Add($node); $code.Clear(); $inCode = $false
            }
            else { [void]$code.Add($ln) }
            continue
        }
        if ($ln -match '^\s*```(\w*)') { & $flushPara; & $flushList; $inCode = $true; $lang = $Matches[1]; continue }
        if ($ln -match '^(#{1,6})\s+(.+)$') {
            & $flushPara; & $flushList
            [void]$content.Add(@{ type = 'heading'; attrs = @{ level = $Matches[1].Length }; content = @(@{ type = 'text'; text = $Matches[2].Trim() }) })
            continue
        }
        if ($ln -match '^\s*[-*]\s+(.+)$' -or $ln -match '^\s*\d+[.)]\s+(.+)$') {
            $t = $Matches[1]
            $kind = if ($ln -match '^\s*\d+[.)]\s+') { 'orderedList' } else { 'bulletList' }
            & $flushPara
            if ($listType -and $listType -ne $kind) { & $flushList }
            if ($null -eq $list) { $list = New-Object System.Collections.ArrayList; $listType = $kind }
            [void]$list.Add((& $item $t))
            continue
        }
        if (-not $ln.Trim()) { & $flushPara; & $flushList; continue }
        & $flushList
        [void]$para.Add($ln)
    }
    if ($inCode -and $code.Count -gt 0) { [void]$content.Add(@{ type = 'codeBlock'; content = @(@{ type = 'text'; text = ($code -join "`n") }) }) }
    & $flushPara; & $flushList
    if ($content.Count -eq 0) { [void]$content.Add(@{ type = 'paragraph'; content = @() }) }
    return @{ type = 'doc'; version = 1; content = @($content) }
}

function ConvertTo-WikiInline([string]$Text) {
    $t = [regex]::Replace($Text, '`([^`]+)`', { param($m) '{{' + $m.Groups[1].Value.Trim() + '}}' })
    $t = [regex]::Replace($t, '\*\*(.+?)\*\*|__(.+?)__', { param($m) '*' + $m.Groups[1].Value + $m.Groups[2].Value + '*' })
    $t = [regex]::Replace($t, '\[([^\]]+)\]\(([^)\s]+)\)', { param($m) '[' + $m.Groups[1].Value + '|' + $m.Groups[2].Value + ']' })
    return $t
}

function ConvertTo-Wiki([string]$Text) {
    # Markdown -> Jira wiki markup (texts of the REST v2 of Server / Data Center): headings, lists, code
    # blocks, tables, quotes, bold, inline code and links.
    $out = New-Object System.Collections.ArrayList
    $lines = ($Text -replace "`r", '') -split "`n"
    $i = 0
    while ($i -lt $lines.Count) {
        $ln = $lines[$i]
        if ($ln -match '^\s*```\s*([\w+#.-]*)\s*$') {
            $lang = $Matches[1]
            [void]$out.Add($(if ($lang) { "{code:$lang}" } else { '{noformat}' }))
            $i++
            while ($i -lt $lines.Count -and $lines[$i] -notmatch '^\s*```') { [void]$out.Add($lines[$i]); $i++ }
            [void]$out.Add($(if ($lang) { '{code}' } else { '{noformat}' }))
            $i++; continue
        }
        if ($ln -match '^(#{1,6})\s+(.*?)\s*#*\s*$') { [void]$out.Add("h$($Matches[1].Length). " + (ConvertTo-WikiInline $Matches[2])); $i++; continue }
        if ($ln.TrimStart().StartsWith('|') -and ($i + 1) -lt $lines.Count -and $lines[$i + 1] -match '^\s*\|?\s*:?-{3,}') {
            $cells = { param($l) $x = $l.Trim(); if ($x.StartsWith('|')) { $x = $x.Substring(1) }; if ($x.EndsWith('|')) { $x = $x.Substring(0, $x.Length - 1) }; @($x -split '\|' | ForEach-Object { ConvertTo-WikiInline $_.Trim() }) }
            [void]$out.Add('||' + ((& $cells $ln) -join '||') + '||')
            $i += 2
            while ($i -lt $lines.Count -and $lines[$i].Trim().StartsWith('|')) { [void]$out.Add('|' + ((& $cells $lines[$i]) -join '|') + '|'); $i++ }
            continue
        }
        if ($ln -match '^(\s*)([-*+]|\d+[.)])\s+(.*)$') {
            $depth = [int][Math]::Floor($Matches[1].Replace("`t", '    ').Length / 2) + 1
            $mark = if ($Matches[2] -match '^\d') { '#' } else { '*' }
            [void]$out.Add(($mark * $depth) + ' ' + (ConvertTo-WikiInline $Matches[3])); $i++; continue
        }
        if ($ln -match '^\s*>\s?(.*)$') { [void]$out.Add('bq. ' + (ConvertTo-WikiInline $Matches[1])); $i++; continue }
        if ($ln -match '^\s*([-*_])(\s*\1){2,}\s*$') { [void]$out.Add('----'); $i++; continue }
        [void]$out.Add((ConvertTo-WikiInline $ln)); $i++
    }
    return (($out -join "`n").Trim("`n"))
}

function ConvertTo-JiraText([string]$Text) {
    # A text field in the format of the company's Jira: ADF on REST v3, wiki markup on REST v2.
    if ((Get-JiraCaps).api -eq '3') { return (ConvertTo-Adf $Text) }
    return (ConvertTo-Wiki $Text)
}

function Get-AccountId($User) {
    if (-not $User) { return $null }
    foreach ($p in 'accountId', 'name', 'key') { if ($User.PSObject.Properties[$p] -and $User.$p) { return $User.$p } }
    return $null
}

function Get-EpicLinkField {
    $all = Invoke-Jira GET '{api}/field'
    $f = @($all | Where-Object { ($_.schema -and [string]$_.schema.custom -like '*:gh-epic-link') -or $_.name -eq 'Epic Link' }) | Select-Object -First 1
    if ($f) { return $f.id }
    return $null
}

function Read-TextArg([string]$Inline, [string]$File, [string]$Name) {
    if ($File) {
        if (-not (Test-Path -LiteralPath $File)) { Fail "file not found: $File" }
        return [System.IO.File]::ReadAllText((Resolve-Path -LiteralPath $File).Path, [System.Text.Encoding]::UTF8)
    }
    return $Inline
}

function Assert-Key {
    if (-not $Key) { Fail "give the issue key (e.g. jira.ps1 $Command NN-1234)" }
    if ($Key -match '/browse/([A-Z][A-Z0-9]+-\d+)') { $script:Key = $Matches[1] }
    elseif ($Key -match 'selectedIssue=([A-Z][A-Z0-9]+-\d+)') { $script:Key = $Matches[1] }
    $script:Key = $script:Key.ToUpper()
    if ($script:Key -notmatch '^[A-Z][A-Z0-9]+-\d+$') { Fail "invalid issue key: $Key" }
}

# ---------------------------------------------------------------------------
# Issue formatting
# ---------------------------------------------------------------------------

function Get-FieldText($Value) {
    if ($null -eq $Value) { return $null }
    if ($Value -is [string] -or $Value -is [ValueType]) { return $Value }
    if ($Value.PSObject.Properties['type'] -and $Value.type -eq 'doc') { return (ConvertFrom-Adf $Value).Trim() }
    if ($Value -is [array]) {
        $items = @($Value | ForEach-Object { Get-FieldText $_ } | Where-Object { $_ })
        if ($items.Count -eq 0) { return $null }
        return $items
    }
    foreach ($p in 'displayName', 'value', 'name', 'key') {
        if ($Value.PSObject.Properties[$p] -and $Value.$p) { return $Value.$p }
    }
    return $Value
}

function Format-Comment($c) {
    [ordered]@{
        id      = $c.id
        author  = $c.author.displayName
        created = $c.created
        updated = $c.updated
        body    = (ConvertFrom-Adf $c.body).Trim()
    }
}

function Format-Issue($issue) {
    $f = $issue.fields
    $names = $issue.names
    $custom = [ordered]@{}
    $acceptance = $null
    foreach ($p in $f.PSObject.Properties) {
        if ($p.Name -notlike 'customfield_*' -or $null -eq $p.Value) { continue }
        $text = Get-FieldText $p.Value
        if ($null -eq $text -or ($text -is [string] -and -not $text.Trim())) { continue }
        $label = if ($names -and $names.PSObject.Properties[$p.Name]) { $names.($p.Name) } else { $p.Name }
        $custom["$label ($($p.Name))"] = $text
        if (-not $acceptance -and $label -match '(?i)acceptance|aceite|crit[eé]rio') { $acceptance = $text }
    }
    $cfg = Get-JiraConfig
    [ordered]@{
        key                = $issue.key
        url                = "$($cfg.BaseUrl)/browse/$($issue.key)"
        summary            = $f.summary
        type               = $f.issuetype.name
        status             = $f.status.name
        priority           = $f.priority.name
        assignee           = $f.assignee.displayName
        reporter           = $f.reporter.displayName
        parent             = if ($f.parent) { "$($f.parent.key) - $($f.parent.fields.summary)" } else { $null }
        labels             = @($f.labels)
        components         = @($f.components | ForEach-Object { $_.name })
        fixVersions        = @($f.fixVersions | ForEach-Object { $_.name })
        created            = $f.created
        updated            = $f.updated
        description        = if ($f.description) { (ConvertFrom-Adf $f.description).Trim() } else { $null }
        acceptanceCriteria = $acceptance
        subtasks           = @($f.subtasks | ForEach-Object { [ordered]@{ key = $_.key; summary = $_.fields.summary; status = $_.fields.status.name } })
        links              = @($f.issuelinks | ForEach-Object {
                if ($_.outwardIssue) { [ordered]@{ relation = $_.type.outward; key = $_.outwardIssue.key; summary = $_.outwardIssue.fields.summary; status = $_.outwardIssue.fields.status.name } }
                elseif ($_.inwardIssue) { [ordered]@{ relation = $_.type.inward; key = $_.inwardIssue.key; summary = $_.inwardIssue.fields.summary; status = $_.inwardIssue.fields.status.name } }
            })
        attachments        = @($f.attachment | ForEach-Object { [ordered]@{ filename = $_.filename; mimeType = $_.mimeType; url = $_.content } })
        comments           = @($f.comment.comments | ForEach-Object { Format-Comment $_ })
        customFields       = $custom
    }
}

function Get-IssueFieldsPayload {
    $fields = @{}
    if ($Summary) { $fields.summary = $Summary }
    $desc = Read-TextArg $Description $DescriptionFile 'Description'
    if ($desc) { $fields.description = ConvertTo-JiraText $desc }
    if ($null -ne $Labels) { $fields.labels = @($Labels | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ }) }
    if ($Parent) { $fields.parent = @{ key = $Parent.ToUpper() } }
    if ($Epic) {
        # Cloud: the parent field (team-managed and current company-managed projects); Server / Data Center: Epic Link.
        if ((Get-JiraCaps).deployment -eq 'cloud') { $fields.parent = @{ key = $Epic.ToUpper() } }
        else {
            $epicField = Get-EpicLinkField
            if ($epicField) { $fields[$epicField] = $Epic.ToUpper() } else { $fields.parent = @{ key = $Epic.ToUpper() } }
        }
    }
    if ($FieldsJson) {
        try { $extra = $FieldsJson | ConvertFrom-Json } catch { Fail "invalid FieldsJson: $($_.Exception.Message)" }
        foreach ($p in $extra.PSObject.Properties) { $fields[$p.Name] = $p.Value }
    }
    return $fields
}

# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

function Invoke-Command-Body {
switch ($Command) {
    'help' {
        Get-Help $PSCommandPath -Detailed
        exit 0
    }
    'config' {
        # Diagnosis without the network: which company and credentials would be used (token masked).
        $cfg = Get-JiraConfig
        Out-Json ([ordered]@{ company = $cfg.Company; name = $cfg.Name; baseUrl = $cfg.BaseUrl; email = $cfg.Email; tokenSource = $cfg.TokenSource; token = (Protect-Token $cfg.Token); config = $cfg.Config })
    }
    'caps' {
        $caps = if ($Refresh) { Get-JiraCaps -Force } else { Get-JiraCaps }
        $cfg = Get-JiraConfig
        Out-Json ([ordered]@{ company = $cfg.Company; site = $cfg.BaseUrl; deployment = $caps.deployment; api = $caps.api; search = $caps.search; auth = $caps.auth; version = (@($caps.version) -join '.'); source = $caps.source; cache = (Get-CachePath) })
    }
    'myself' {
        $me = Invoke-Jira GET '{api}/myself'
        $cfg = Get-JiraConfig
        $caps = Get-JiraCaps
        Out-Json ([ordered]@{ accountId = (Get-AccountId $me); displayName = $me.displayName; email = $me.emailAddress; timeZone = $me.timeZone; baseUrl = $cfg.BaseUrl; company = $cfg.Company; deployment = $caps.deployment; api = $caps.api })
    }
    'get' {
        Assert-Key
        $issue = Invoke-Jira GET "{api}/issue/$($Key)?expand=names&fields=*all"
        if ($Raw) { Out-Json $issue } else { Out-Json (Format-Issue $issue) }
    }
    'comments' {
        Assert-Key
        $all = New-Object System.Collections.ArrayList
        $start = 0
        do {
            $page = Invoke-Jira GET "{api}/issue/$Key/comment?startAt=$start&maxResults=100&orderBy=created"
            foreach ($c in $page.comments) { [void]$all.Add((Format-Comment $c)) }
            $start += @($page.comments).Count
        } while (@($page.comments).Count -gt 0 -and $start -lt $page.total)
        Out-Json ([ordered]@{ key = $Key; total = $all.Count; comments = @($all) })
    }
    'comment' {
        Assert-Key
        $text = Read-TextArg $Body $BodyFile 'Body'
        if (-not $text -or -not $text.Trim()) { Fail 'give the comment with -Body "text" or -BodyFile path' }
        $c = Invoke-Jira POST "{api}/issue/$Key/comment" @{ body = (ConvertTo-JiraText $text) }
        $cfg = Get-JiraConfig
        Out-Json ([ordered]@{ ok = $true; key = $Key; commentId = $c.id; url = "$($cfg.BaseUrl)/browse/$($Key)?focusedCommentId=$($c.id)" })
    }
    'search' {
        if (-not $Jql) { Fail 'give the query with -Jql "project = NN AND ..."' }
        $issues = New-Object System.Collections.ArrayList
        $searchFields = @('summary', 'status', 'issuetype', 'priority', 'assignee', 'updated')
        $addRow = { param($i) [void]$issues.Add([ordered]@{ key = $i.key; summary = $i.fields.summary; type = $i.fields.issuetype.name; status = $i.fields.status.name; priority = $i.fields.priority.name; assignee = $i.fields.assignee.displayName; updated = $i.fields.updated }) }
        if ((Get-JiraCaps).search -eq 'jql') {
            # Cloud: POST /rest/api/3/search/jql, paginated by nextPageToken; a site without it falls back to /search.
            $token = $null
            try {
                do {
                    $payload = @{ jql = $Jql; maxResults = [Math]::Min($Max - $issues.Count, 100); fields = $searchFields }
                    if ($token) { $payload.nextPageToken = $token }
                    $page = Invoke-Jira POST '{api}/search/jql' $payload
                    foreach ($i in $page.issues) { & $addRow $i }
                    $token = $page.nextPageToken
                } while ($token -and $issues.Count -lt $Max -and @($page.issues).Count -gt 0)
            }
            catch {
                if (-not ([string]$_.Exception.Message).StartsWith('JARVIS_ROUTE_GONE|')) { throw }
                $script:Caps.search = 'legacy'
                Write-CapsCache (Get-JiraConfig).BaseUrl @{ deployment = $script:Caps.deployment; search = 'legacy' }
            }
        }
        if ((Get-JiraCaps).search -ne 'jql') {
            # /rest/api/{3,2}/search, paginated by startAt (Server / Data Center, or a Cloud site without /search/jql).
            $start = 0
            do {
                $page = Invoke-Jira POST '{api}/search' @{ jql = $Jql; startAt = $start; maxResults = [Math]::Min($Max - $issues.Count, 100); fields = $searchFields }
                foreach ($i in $page.issues) { & $addRow $i }
                $start += @($page.issues).Count
            } while (@($page.issues).Count -gt 0 -and $issues.Count -lt $Max -and $start -lt $page.total)
        }
        Out-Json ([ordered]@{ jql = $Jql; count = $issues.Count; issues = @($issues) })
    }
    'transitions' {
        Assert-Key
        $t = Invoke-Jira GET "{api}/issue/$Key/transitions"
        Out-Json ([ordered]@{ key = $Key; transitions = @($t.transitions | ForEach-Object { [ordered]@{ id = $_.id; name = $_.name; to = $_.to.name } }) })
    }
    'transition' {
        Assert-Key
        if (-not $To) { Fail 'give the destination with -To "<nome da transição, status de destino ou id>"' }
        $t = Invoke-Jira GET "{api}/issue/$Key/transitions"
        $match = @($t.transitions | Where-Object { $_.id -eq $To -or $_.name -eq $To -or $_.to.name -eq $To }) | Select-Object -First 1
        if (-not $match) { Fail ("transition '$To' not available for $Key. Options: " + (($t.transitions | ForEach-Object { "$($_.name) -> $($_.to.name) [$($_.id)]" }) -join '; ')) }
        [void](Invoke-Jira POST "{api}/issue/$Key/transitions" @{ transition = @{ id = $match.id } })
        Out-Json ([ordered]@{ ok = $true; key = $Key; transition = $match.name; status = $match.to.name })
    }
    'create' {
        if (-not $Project -or -not $Summary) { Fail 'give -Project <CHAVE-DO-PROJETO> and -Summary "<título>"' }
        $fields = Get-IssueFieldsPayload
        $fields.project = @{ key = $Project.ToUpper() }
        $fields.issuetype = @{ name = $Type }
        $r = Invoke-Jira POST '{api}/issue' @{ fields = $fields }
        $cfg = Get-JiraConfig
        Out-Json ([ordered]@{ ok = $true; key = $r.key; id = $r.id; url = "$($cfg.BaseUrl)/browse/$($r.key)" })
    }
    'update' {
        Assert-Key
        $fields = Get-IssueFieldsPayload
        if ($fields.Count -eq 0) { Fail 'nothing to update: use -Summary, -Description/-DescriptionFile, -Labels, -Parent, -Epic or -FieldsJson' }
        [void](Invoke-Jira PUT "{api}/issue/$Key" @{ fields = $fields })
        Out-Json ([ordered]@{ ok = $true; key = $Key; updated = @($fields.Keys) })
    }
}
}

# A route that answered as missing (an API version the site does not have): detect again and, when the
# version changed, run the command once more.
try { Invoke-Command-Body }
catch {
    $message = [string]$_.Exception.Message
    if (-not $message.StartsWith('JARVIS_ROUTE_GONE|')) { throw }
    if (-not (Update-CapsAfterRouteGone)) { Fail ($message.Substring(18) + ' (route missing; the detected version did not change)') 1 }
    try { Invoke-Command-Body }
    catch {
        $again = [string]$_.Exception.Message
        if ($again.StartsWith('JARVIS_ROUTE_GONE|')) { Fail ($again.Substring(18) + ' (route missing)') 1 }
        throw
    }
}
exit 0
