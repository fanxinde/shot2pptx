#!/usr/bin/env pwsh
<#
.SYNOPSIS
    Install the shot2pptx skill into an agent's user-level skills directory.

.DESCRIPTION
    Copies the repository's skill/ folder (SKILL.md, scripts/, references/, themes/, macros/, examples/)
    to <skills-root>/shot2pptx. The target folder name must be shot2pptx, because the SKILL.md name
    field is shot2pptx.

.PARAMETER Product
    Which product's skills directory to use: trae-cn (default), trae (international) or claude.

.PARAMETER Dest
    Explicit destination folder. Overrides -Product.

.PARAMETER Force
    Replace an existing installation instead of stopping.

.EXAMPLE
    .\install.ps1

.EXAMPLE
    .\install.ps1 -Product claude -Force

.EXAMPLE
    .\install.ps1 -Dest 'D:\skills\shot2pptx'
#>
[CmdletBinding()]
param(
    [ValidateSet('trae-cn', 'trae', 'claude')]
    [string]$Product = 'trae-cn',
    [string]$Dest,
    [switch]$Force
)

$ErrorActionPreference = 'Stop'

$source = Join-Path $PSScriptRoot 'skill'
if (-not (Test-Path (Join-Path $source 'SKILL.md'))) {
    throw "skill/SKILL.md not found next to this script (looked in '$source'). Run the script from a clone of the repository."
}

if (-not $Dest) {
    $root = switch ($Product) {
        'trae-cn' { Join-Path $HOME '.trae-cn\skills' }
        'trae'    { Join-Path $HOME '.trae\skills' }
        'claude'  { Join-Path $HOME '.claude\skills' }
    }
    $Dest = Join-Path $root 'shot2pptx'
}

if (Test-Path $Dest) {
    $existing = Get-ChildItem $Dest -Force
    if ($existing.Count -gt 0 -and -not $Force) {
        throw "'$Dest' already exists and is not empty. Re-run with -Force to replace it, or pass -Dest to install somewhere else."
    }
    Remove-Item $Dest -Recurse -Force
}

New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Dest) | Out-Null
Copy-Item $source $Dest -Recurse -Force
Get-ChildItem $Dest -Recurse -Force -Include '__pycache__' | Remove-Item -Recurse -Force

$files = (Get-ChildItem $Dest -Recurse -File).Count
Write-Host "Installed shot2pptx -> $Dest  ($files files)"
Write-Host ""
Write-Host "Next: install the Python dependencies once"
Write-Host "  pip install -r `"$(Join-Path $Dest 'requirements.txt')`""
Write-Host ""
Write-Host "Then ask your agent for a task such as:"
Write-Host '  "rebuild this slide screenshot as an editable pptx"'
