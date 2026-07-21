[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [string]$AgentsSkills = "$env:USERPROFILE\.agents\skills",
    [string]$CodexSkills = "$env:USERPROFILE\.codex\skills",
    [switch]$Prune
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Resolve-FullPath([string]$Path) {
    $executionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Path)
}

$agentsRoot = Resolve-FullPath $AgentsSkills
$codexRoot = Resolve-FullPath $CodexSkills

if (-not (Test-Path -LiteralPath $agentsRoot -PathType Container)) {
    throw "Agents skills directory does not exist: $agentsRoot"
}

if (-not (Test-Path -LiteralPath $codexRoot -PathType Container)) {
    New-Item -ItemType Directory -Path $codexRoot | Out-Null
}

$created = 0
$kept = 0
$skipped = 0
$errors = 0
$sourceSkillNames = [System.Collections.Generic.HashSet[string]]::new([System.StringComparer]::OrdinalIgnoreCase)

Get-ChildItem -LiteralPath $agentsRoot -Directory -Force | ForEach-Object {
    $name = $_.Name
    if ($name.StartsWith('.')) {
        $skipped++
        Write-Host "skip hidden: $name"
        return
    }

    $source = $_.FullName
    $skillFile = Join-Path $source 'SKILL.md'
    if (-not (Test-Path -LiteralPath $skillFile -PathType Leaf)) {
        $skipped++
        Write-Host "skip no SKILL.md: $name"
        return
    }

    [void]$sourceSkillNames.Add($name)
    $dest = Join-Path $codexRoot $name

    if (Test-Path -LiteralPath $dest) {
        $item = Get-Item -LiteralPath $dest -Force
        if ($item.LinkType -eq 'Junction' -and $item.Target -eq $source) {
            $kept++
            Write-Host "keep: $name"
            return
        }

        if ($item.LinkType -eq 'Junction') {
            Write-Warning "skip existing junction with different target: $dest -> $($item.Target)"
        } else {
            Write-Warning "skip existing non-junction path: $dest"
        }
        $errors++
        return
    }

    if ($PSCmdlet.ShouldProcess($dest, "Create junction to $source")) {
        New-Item -ItemType Junction -Path $dest -Target $source | Out-Null
    }
    $created++
    Write-Host "create: $name"
}

if ($Prune) {
    Get-ChildItem -LiteralPath $codexRoot -Directory -Force | ForEach-Object {
        $name = $_.Name
        if ($name.StartsWith('.')) {
            return
        }

        if ($_.LinkType -eq 'Junction' -and -not $sourceSkillNames.Contains($name)) {
            if ($PSCmdlet.ShouldProcess($_.FullName, 'Remove stale junction')) {
                Remove-Item -LiteralPath $_.FullName
            }
            Write-Host "prune: $name"
        }
    }
}

Write-Host "Done. created=$created kept=$kept skipped=$skipped errors=$errors"
if ($errors -gt 0) {
    exit 1
}
