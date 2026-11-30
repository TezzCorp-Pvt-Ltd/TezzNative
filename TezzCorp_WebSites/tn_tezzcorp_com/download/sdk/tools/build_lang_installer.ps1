#!/usr/bin/env pwsh
# Compatibility entry point: build the CLI toolchain Windows MSI.
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..\..\..')).Path
$BuildScript = Join-Path $RepoRoot 'tools\installer\build_msi.ps1'
if (-not (Test-Path -LiteralPath $BuildScript)) { throw "MSI build script not found: $BuildScript" }
& $BuildScript @args
if ($LASTEXITCODE -and $LASTEXITCODE -ne 0) { throw "MSI build failed with exit code $LASTEXITCODE." }
