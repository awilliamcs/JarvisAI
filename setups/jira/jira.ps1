<#
.SYNOPSIS
    jira.ps1 - client of the Jira Cloud REST API (v3) used by the Jarvis IA agents.

.DESCRIPTION
    Authenticates with the email + API token (Basic auth) of the chosen COMPANY, read from the
    companies[] block of the Jarvis IA configuration file (written by setups/setup.py):

        -Company <id>        company (or the JARVIS_COMPANY environment variable)
        -Config <caminho>    configuration file; default: JARVIS_CONFIG (the usage file) and
                             ~/.jarvis/config.json, the first that exists
        JIRA_API_TOKEN_<ID>  token of the company when it is not in the file (store_token = false);
                             <ID> = id in uppercase, with anything that is not a letter/digit replaced by "_"

    Without -Company: uses the only configured company; with several, it requires -Company (code 2).

    The output is always JSON in UTF-8 (easy to read by agents and scripts). Texts in
    Atlassian Document Format (description, comments) are converted to plain
    text on read, and plain text is converted to ADF on write.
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

    Exit codes: 0 ok, 1 Jira API error, 2 usage or configuration error.
#>
[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [ValidateSet('help', 'config', 'myself', 'get', 'comments', 'comment', 'search', 'transitions', 'transition', 'create', 'update')]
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
    [string]$FieldsJson,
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
        if (-not $chosen.Email) { $missing += 'jira.email' }
        if (-not $token) { $missing += "jira.token (or the variable $envName)" }
        if ($missing.Count -gt 0) { Fail ("company '$($chosen.Id)' with incomplete Jira: " + ($missing -join ', ') + ". Run: python setups/setup.py --company $($chosen.Id)") }
        $cfg = @{ Company = $chosen.Id; Name = $chosen.Name; BaseUrl = $chosen.BaseUrl; Email = $chosen.Email; Token = $token; TokenSource = $source; Config = $path }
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

function Invoke-Jira([string]$Method, [string]$Path, $Payload = $null) {
    $cfg = Get-JiraConfig
    $pair = "$($cfg.Email):$($cfg.Token)"
    $auth = [Convert]::ToBase64String([System.Text.Encoding]::UTF8.GetBytes($pair))
    $params = @{
        Method      = $Method
        Uri         = "$($cfg.BaseUrl)$Path"
        Headers     = @{ Authorization = "Basic $auth"; Accept = 'application/json' }
        ContentType = 'application/json; charset=utf-8'
        UseBasicParsing = $true
    }
    if ($null -ne $Payload) {
        $json = $Payload | ConvertTo-Json -Depth 30 -Compress
        $params.Body = [System.Text.Encoding]::UTF8.GetBytes($json)
    }
    try {
        $resp = Invoke-WebRequest @params
    }
    catch {
        $status = $null
        if ($_.Exception.Response) { $status = [int]$_.Exception.Response.StatusCode }
        $detail = $_.ErrorDetails.Message
        if (-not $detail) { $detail = $_.Exception.Message }
        $hint = switch ($status) {
            401 { ' (invalid email or token for this company - run python setups/setup.py --company <id> again)' }
            403 { ' (no permission for this operation)' }
            404 { ' (issue/resource not found or no read permission)' }
            default { '' }
        }
        Fail ("HTTP $status $Method $Path$hint`n$detail") 1
    }
    # Decodes as UTF-8 regardless of the charset reported (avoids corrupted accents on 5.1).
    $stream = $resp.RawContentStream
    if (-not $stream -or $stream.Length -eq 0) { return $null }
    $stream.Position = 0
    $text = (New-Object System.IO.StreamReader($stream, [System.Text.Encoding]::UTF8)).ReadToEnd()
    if (-not $text.Trim()) { return $null }
    return $text | ConvertFrom-Json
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
    if ($desc) { $fields.description = ConvertTo-Adf $desc }
    if ($null -ne $Labels) { $fields.labels = @($Labels | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ }) }
    if ($Parent) { $fields.parent = @{ key = $Parent.ToUpper() } }
    if ($FieldsJson) {
        try { $extra = $FieldsJson | ConvertFrom-Json } catch { Fail "invalid FieldsJson: $($_.Exception.Message)" }
        foreach ($p in $extra.PSObject.Properties) { $fields[$p.Name] = $p.Value }
    }
    return $fields
}

# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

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
    'myself' {
        $me = Invoke-Jira GET '/rest/api/3/myself'
        $cfg = Get-JiraConfig
        Out-Json ([ordered]@{ accountId = $me.accountId; displayName = $me.displayName; email = $me.emailAddress; timeZone = $me.timeZone; baseUrl = $cfg.BaseUrl; company = $cfg.Company })
    }
    'get' {
        Assert-Key
        $issue = Invoke-Jira GET "/rest/api/3/issue/$($Key)?expand=names&fields=*all"
        if ($Raw) { Out-Json $issue } else { Out-Json (Format-Issue $issue) }
    }
    'comments' {
        Assert-Key
        $all = New-Object System.Collections.ArrayList
        $start = 0
        do {
            $page = Invoke-Jira GET "/rest/api/3/issue/$Key/comment?startAt=$start&maxResults=100&orderBy=created"
            foreach ($c in $page.comments) { [void]$all.Add((Format-Comment $c)) }
            $start += @($page.comments).Count
        } while (@($page.comments).Count -gt 0 -and $start -lt $page.total)
        Out-Json ([ordered]@{ key = $Key; total = $all.Count; comments = @($all) })
    }
    'comment' {
        Assert-Key
        $text = Read-TextArg $Body $BodyFile 'Body'
        if (-not $text -or -not $text.Trim()) { Fail 'give the comment with -Body "text" or -BodyFile path' }
        $c = Invoke-Jira POST "/rest/api/3/issue/$Key/comment" @{ body = (ConvertTo-Adf $text) }
        $cfg = Get-JiraConfig
        Out-Json ([ordered]@{ ok = $true; key = $Key; commentId = $c.id; url = "$($cfg.BaseUrl)/browse/$($Key)?focusedCommentId=$($c.id)" })
    }
    'search' {
        if (-not $Jql) { Fail 'give the query with -Jql "project = NN AND ..."' }
        $issues = New-Object System.Collections.ArrayList
        $token = $null
        do {
            $payload = @{ jql = $Jql; maxResults = [Math]::Min($Max - $issues.Count, 100); fields = @('summary', 'status', 'issuetype', 'priority', 'assignee', 'updated') }
            if ($token) { $payload.nextPageToken = $token }
            $page = Invoke-Jira POST '/rest/api/3/search/jql' $payload
            foreach ($i in $page.issues) {
                [void]$issues.Add([ordered]@{ key = $i.key; summary = $i.fields.summary; type = $i.fields.issuetype.name; status = $i.fields.status.name; priority = $i.fields.priority.name; assignee = $i.fields.assignee.displayName; updated = $i.fields.updated })
            }
            $token = $page.nextPageToken
        } while ($token -and $issues.Count -lt $Max -and @($page.issues).Count -gt 0)
        Out-Json ([ordered]@{ jql = $Jql; count = $issues.Count; issues = @($issues) })
    }
    'transitions' {
        Assert-Key
        $t = Invoke-Jira GET "/rest/api/3/issue/$Key/transitions"
        Out-Json ([ordered]@{ key = $Key; transitions = @($t.transitions | ForEach-Object { [ordered]@{ id = $_.id; name = $_.name; to = $_.to.name } }) })
    }
    'transition' {
        Assert-Key
        if (-not $To) { Fail 'give the destination with -To "<nome da transição, status de destino ou id>"' }
        $t = Invoke-Jira GET "/rest/api/3/issue/$Key/transitions"
        $match = @($t.transitions | Where-Object { $_.id -eq $To -or $_.name -eq $To -or $_.to.name -eq $To }) | Select-Object -First 1
        if (-not $match) { Fail ("transition '$To' not available for $Key. Options: " + (($t.transitions | ForEach-Object { "$($_.name) -> $($_.to.name) [$($_.id)]" }) -join '; ')) }
        [void](Invoke-Jira POST "/rest/api/3/issue/$Key/transitions" @{ transition = @{ id = $match.id } })
        Out-Json ([ordered]@{ ok = $true; key = $Key; transition = $match.name; status = $match.to.name })
    }
    'create' {
        if (-not $Project -or -not $Summary) { Fail 'give -Project <CHAVE-DO-PROJETO> and -Summary "<título>"' }
        $fields = Get-IssueFieldsPayload
        $fields.project = @{ key = $Project.ToUpper() }
        $fields.issuetype = @{ name = $Type }
        $r = Invoke-Jira POST '/rest/api/3/issue' @{ fields = $fields }
        $cfg = Get-JiraConfig
        Out-Json ([ordered]@{ ok = $true; key = $r.key; id = $r.id; url = "$($cfg.BaseUrl)/browse/$($r.key)" })
    }
    'update' {
        Assert-Key
        $fields = Get-IssueFieldsPayload
        if ($fields.Count -eq 0) { Fail 'nothing to update: use -Summary, -Description/-DescriptionFile, -Labels, -Parent or -FieldsJson' }
        [void](Invoke-Jira PUT "/rest/api/3/issue/$Key" @{ fields = $fields })
        Out-Json ([ordered]@{ ok = $true; key = $Key; updated = @($fields.Keys) })
    }
}
exit 0
