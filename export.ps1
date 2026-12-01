<#
.SYNOPSIS
  Devin bundle exporter (Windows / PowerShell).
  Regenerates the FULL Devin CLI setup in the bundle from the live config on this machine.

.DESCRIPTION
  Exports the complete Devin CLI setup:
    - AGENTS.md (consolidated rules)
    - agents/ (custom subagent profiles)
    - skills/ (auto-discovers ALL skill directories, not just manifest-listed)
    - config.json (model, theme, attribution — org_id MASKED by default; hooks stripped, source is hooks.v1.json)
    - scripts/ (hook Python scripts: check-ai-signature, check-push-green, post-compaction-reminder)
    - data/ (model context windows and thresholds)
    - mcp_config.json (MCP server config — tokens MASKED by default)
    - credentials.toml (API keys — ALL values MASKED by default, use -NoMask for real)

  Secrets masking:
    - credentials.toml: ALL values replaced with MASKED (file has API keys)
    - config.json: org_id replaced with MASKED
    - mcp_config.json: env values (API_KEY, TOKEN, etc.) replaced with MASKED
    - Use -NoMask to export real secrets (required to restore credentials on another machine)

  Pre-push validation:
    - All .json files must parse
    - All .py files in scripts/ must have valid syntax
    - If validation fails, push is ABORTED

.PARAMETER DryRun
  Show what would be copied without writing.

.PARAMETER Commit
  After export, stage the exported paths and git commit with a generated message.

.PARAMETER Push
  After commit, validate + git push. Implies -Commit.

.PARAMETER NoMask
  Do NOT mask secrets. Required to export real credentials for restoration.
  WARNING: credentials.toml contains API keys. Only use on trusted machines.

.EXAMPLE
  .\export.ps1                    # export with masked secrets
  .\export.ps1 -DryRun            # show what would be copied
  .\export.ps1 -Commit -Push      # export + commit + validate + push
  .\export.ps1 -NoMask -Commit    # export real secrets + commit (do NOT push unmasked to public repo)
#>
[CmdletBinding()]
param(
  [switch]$DryRun,
  [switch]$Commit,
  [switch]$Push,
  [switch]$NoMask,
  [switch]$Force
)

$ErrorActionPreference = "Stop"
$bundleRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$devinHome  = Join-Path $env:APPDATA "devin"

# Bundle destination paths
$rulesDst      = Join-Path $bundleRoot "AGENTS.md"
$agentsDst     = Join-Path $bundleRoot "agents"
$skillsDst     = Join-Path $bundleRoot "skills"
$configDst     = Join-Path $bundleRoot "config.json"
$scriptsDst    = Join-Path $bundleRoot "scripts"
$dataDst       = Join-Path $bundleRoot "data"
$mcpDst        = Join-Path $bundleRoot "mcp_config.json"
$credsDst      = Join-Path $bundleRoot "credentials.toml"
$devinDst      = Join-Path $bundleRoot ".devin"

# Source paths
$rulesSrc      = Join-Path $devinHome "AGENTS.md"
$agentsSrc     = Join-Path $devinHome "agents"
$skillsSrc     = Join-Path $devinHome "skills"
$configSrc     = Join-Path $devinHome "config.json"
$scriptsSrc    = Join-Path $devinHome "scripts"
$dataSrc       = Join-Path $devinHome "data"
$mcpSrc        = Join-Path $devinHome "mcp_config.json"
$credsSrc      = Join-Path $devinHome "credentials.toml"
$docsSrc       = Join-Path $devinHome "docs"

$script:Warnings = @()

function Write-Step($msg) { Write-Host "`n[*] $msg" -ForegroundColor Cyan }
function Write-Ok($msg)   { Write-Host "    [+] $msg" -ForegroundColor Green }
function Write-Skip($msg) { Write-Host "    [~] $msg" -ForegroundColor Yellow }
function Write-Warn($msg) { Write-Host "    [!] $msg" -ForegroundColor Yellow }
function Write-Err($msg)  { Write-Host "    [x] $msg" -ForegroundColor Red }

# Preflight: fail fast on hosts missing core cmdlets (broken PS5.1 module
# sets) instead of dying mid-copy (issue #412).
$requiredCmdlets = 'Get-ChildItem','Copy-Item','Get-Content','Set-Content','Join-Path','Test-Path','Resolve-Path','Get-Date','Write-Host','Get-Command'
$missingCmdlets = $requiredCmdlets | Where-Object { -not (Get-Command $_ -ErrorAction SilentlyContinue) }
if ($missingCmdlets) {
  Write-Host "[x] missing required cmdlets: $($missingCmdlets -join ', ')" -ForegroundColor Red
  Write-Host "    export.ps1 requires Windows PowerShell 5.1+ or pwsh 7+ with working inbox modules." -ForegroundColor Red
  exit 1
}

# --- Helpers ---

function Get-FolderHash($path, $exclude = $null) {
  if (-not (Test-Path $path)) { return $null }
  $base = (Resolve-Path $path).Path
  $files = Get-ChildItem $base -Recurse -File | Sort-Object FullName
  if ($exclude) { $files = $files | Where-Object { $_.FullName -notmatch $exclude } }
  if ($files.Count -eq 0) { return "" }
  # hash + relative path per line, mirroring `sha256sum` output in the
  # Bash dir_hash: a pure rename must change the folder hash.
  $hashes = $files | ForEach-Object {
    $rel = $_.FullName.Substring($base.Length).TrimStart('\','/') -replace '\\','/'
    (Get-FileHash256 $_.FullName) + "  ./" + $rel
  }
  return ($hashes -join "`n")
}

# Copy a directory tree, skipping paths matching $exclude (regex on FullName).
# When $exclude is null, falls back to a plain recursive copy.
function Copy-FilteredDir($src, $dst, $exclude = $null) {
  if (-not $exclude) {
    Copy-Item $src $dst -Recurse -Force
    return
  }
  New-Item -ItemType Directory -Force -Path $dst | Out-Null
  Get-ChildItem $src -Recurse -File | Where-Object { $_.FullName -notmatch $exclude } | ForEach-Object {
    $rel = $_.FullName.Substring($src.Length).TrimStart('\', '/')
    $target = Join-Path $dst $rel
    New-Item -ItemType Directory -Force -Path (Split-Path $target -Parent) | Out-Null
    Copy-Item $_.FullName $target -Force
  }
}

function Get-FileHash256($path) {
  if (-not (Test-Path $path)) { return $null }
  $sha = [Security.Cryptography.SHA256]::Create()
  try {
    return ([BitConverter]::ToString($sha.ComputeHash([IO.File]::ReadAllBytes($path))) -replace '-','')
  } finally { $sha.Dispose() }
}

function Write-FileLF($path, $content) {
  $lf = $content -replace "`r`n", "`n"
  $utf8NoBom = [Text.UTF8Encoding]::new($false)
  [IO.File]::WriteAllText($path, $lf, $utf8NoBom)
}

# --- Managed block helpers (AGENTS.md) ---
# Mirrors managed_block_* in export.sh: the bundle owns content between the
# markers; everything outside is user-local and is never exported.
$script:MbBegin = '<!-- devin-bundle:begin -->'
$script:MbEnd   = '<!-- devin-bundle:end -->'

function Get-ManagedBlockState($path) {
  $inblock = $false; $beg = 0; $end = 0; $mal = $false
  foreach ($l in (Get-Content $path -Encoding UTF8)) {
    $t = $l -replace "`r$", ""
    if ($t -eq $MbBegin) { if ($inblock -or $end -gt 0) { $mal = $true }; $inblock = $true; $beg++; continue }
    if ($t -eq $MbEnd)   { if (-not $inblock) { $mal = $true }; $inblock = $false; $end++; continue }
  }
  if ($mal -or $inblock -or $end -gt 1) { return 'malformed' }
  if ($beg -eq 0) { return 'absent' }
  return 'ok'
}

function Get-ManagedBlockBody($path) {
  $inblock = $false; $body = New-Object System.Collections.Generic.List[string]
  foreach ($l in (Get-Content $path -Encoding UTF8)) {
    $t = $l -replace "`r$", ""
    if ($t -eq $MbBegin) { $inblock = $true; continue }
    if ($t -eq $MbEnd)   { $inblock = $false; continue }
    if ($inblock) { $body.Add($l) }
  }
  return ($body -join "`n")
}

function Copy-TopFiles($src, $dst, $label) {
  if (-not (Test-Path $src)) {
    Write-Skip "$label (source not found: $src)"
    return 0
  }
  if ($DryRun) {
    $count = (Get-ChildItem $src -File).Count
    Write-Skip "would copy $count files from $src"
    return $count
  }
  if (Test-Path $dst) { Remove-Item $dst -Recurse -Force }
  New-Item -ItemType Directory -Path $dst -Force | Out-Null
  Get-ChildItem $src -File | Copy-Item -Destination $dst -Force
  $count = (Get-ChildItem $dst -File).Count
  Write-Ok "$label ($count files)"
  return $count
}

function Copy-DirRecursive($src, $dst, $label, $exclude = '\\__pycache__\\|\.pyc$') {
  # Python bytecode caches are never exported (default $exclude).
  if (-not (Test-Path $src)) {
    Write-Skip "$label (source not found: $src)"
    return 0
  }
  if ($DryRun) {
    $count = (Get-ChildItem $src -Recurse -File | Where-Object { $_.FullName -notmatch $exclude }).Count
    Write-Skip "would copy $count files from $src"
    return $count
  }
  if (Test-Path $dst) { Remove-Item $dst -Recurse -Force }
  Copy-FilteredDir $src $dst $exclude
  $count = (Get-ChildItem $dst -Recurse -File).Count
  Write-Ok "$label ($count files)"
  return $count
}

function Report-Stale($src, $dst, $label) {
  # Export is one-way (live -> bundle); items deleted upstream persist
  # silently. Auto-delete is unsafe both ways, so only report.
  if (-not (Test-Path $src) -or -not (Test-Path $dst)) { return }
  Get-ChildItem $dst | ForEach-Object {
    if (-not (Test-Path (Join-Path $src $_.Name))) {
      Write-Warn "$label`: $($_.Name) is bundle-only (not in live config) -- kept; remove manually if unintended"
    }
  }
}

function Mask-JsonSecrets($content) {
  if ($NoMask) { return $content }
  $masked = $content
  # Mask org_id in config.json
  $masked = $masked -replace '("org_id"\s*:\s*")[^"]+', '$1MASKED'
  # Mask any JSON "key": "value" pair whose KEY NAME looks secret --
  # exact-name whitelists miss GITHUB_PAT, Authorization, client_secret, ...
  $masked = $masked -replace '(?i)("[^"]*(?:token|secret|key|password|passwd|auth|bearer|credential|private|pat)[^"]*"\s*:\s*")[^"]+', '$1MASKED'
  # Mask URLs with embedded credentials
  $masked = $masked -replace '(https://[^/\s]+:[^@/]+@)', 'https://MASKED@'
  return $masked
}

function Mask-TomlSecrets($content) {
  if ($NoMask) { return $content }
  # credentials.toml: mask all values after =, preserve keys.
  # Multiline values leak via continuation lines otherwise: a line
  # inside `key = [ ... ]` or `key = """..."""` has no `=` and would
  # be copied raw, so we drop lines until the opener closes.
  $lines = $content -split "`n"
  $masked = @()
  $skipUntil = $null
  foreach ($line in $lines) {
    if ($null -ne $skipUntil) {
      if ($line.Contains($skipUntil)) { $skipUntil = $null }
      continue
    }
    if ($line -match '^\s*#' -or $line -match '^\s*\[' -or $line.Trim() -eq "") {
      $masked += $line
      continue
    }
    if ($line -match '^(\s*\S+\s*=\s*)(.+)$') {
      $rhs = $Matches[2].Trim()
      $masked += "$($Matches[1])`"MASKED`""
      if ($rhs.StartsWith('[') -and -not $rhs.Contains(']')) { $skipUntil = ']' }
      elseif ($rhs.StartsWith('"""') -and (($rhs.Length - $rhs.Replace('"""','').Length) / 3) -eq 1) { $skipUntil = '"""' }
      elseif ($rhs.StartsWith("'''") -and (($rhs.Length - $rhs.Replace("'''",'').Length) / 3) -eq 1) { $skipUntil = "'''" }
    } else {
      $masked += $line
    }
  }
  return ($masked -join "`n")
}

function Test-JsonFile($path) {
  if (-not (Test-Path $path)) { return $true }
  try {
    $null = Get-Content $path -Raw | ConvertFrom-Json -ErrorAction Stop
    return $true
  } catch {
    return $false
  }
}

function Test-PythonSyntax($path) {
  if (-not (Test-Path $path)) { return $true }
  try {
    # Use ast.parse to validate syntax without writing .pyc files
    $code = "import ast, sys; ast.parse(open(sys.argv[1], encoding='utf-8').read())"
    $null = & python -c $code $path 2>&1
    return $LASTEXITCODE -eq 0
  } catch {
    return $false
  }
}

# --- Strip BOM from file (if present) ---
# BOM (EF BB BF) in YAML frontmatter can prevent parsers from recognizing
# the `---` delimiter, causing model/name/allowed-tools fields to be ignored.
function Invoke-StripBom($path) {
  if (-not (Test-Path $path)) { return }
  $bytes = [IO.File]::ReadAllBytes($path)
  if ($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF) {
    if ($DryRun) {
      Write-Skip "would strip BOM from $(Split-Path $path -Leaf)"
    } else {
      $content = [Text.Encoding]::UTF8.GetString($bytes, 3, $bytes.Length - 3)
      $utf8NoBom = [Text.UTF8Encoding]::new($false)
      [IO.File]::WriteAllText($path, $content, $utf8NoBom)
      Write-Ok "stripped BOM from $(Split-Path $path -Leaf)"
    }
  }
}

# --- Case sensitivity detection ---
# Returns $true if case-sensitive, $false if case-insensitive.
function Test-CaseSensitive($path) {
  $testName = ".__casetest_$(Get-Random)"
  $testFile = Join-Path $path $testName
  try {
    Set-Content -Path $testFile -Value "x" -ErrorAction Stop
    $upperFile = Join-Path $path $testName.ToUpper()
    $exists = Test-Path $upperFile
    Remove-Item $testFile -Force -ErrorAction SilentlyContinue
    return -not $exists
  } catch {
    return $true  # assume case-sensitive on error
  }
}

# --- Dedup AGENTS.md case variants ---
# On case-sensitive FSs: removes agents.md (lowercase) if it exists as a
# separate file. On case-insensitive FSs (Windows/WSL /mnt/c, macOS default):
# AGENTS.md and agents.md are the same file — warns about Devin CLI duplicate
# listing (known bug, not fixable from filesystem level).
function Invoke-DedupAgentsMd($dir, $label) {
  $canonical = Join-Path $dir "AGENTS.md"
  if (-not (Test-Path $canonical)) { return }

  if (Test-CaseSensitive $dir) {
    $lower = Join-Path $dir "agents.md"
    if (Test-Path $lower) {
      Write-Warn "${label}: found agents.md (lowercase) duplicate — removing"
      if ($DryRun) {
        Write-Skip "would remove agents.md duplicate"
      } else {
        Remove-Item $lower -Force
        Write-Ok "${label}: removed agents.md duplicate (kept AGENTS.md)"
      }
    }
  } else {
    Write-Skip "${label}: case-insensitive FS — Devin CLI may list AGENTS.md twice (known bug, not fixable here)"
  }
}

# --- Header ---

Write-Host "================================================" -ForegroundColor DarkGray
Write-Host "  Devin Bundle Exporter (Full Setup)" -ForegroundColor White
Write-Host "  Source : $devinHome" -ForegroundColor DarkGray
Write-Host "  Bundle : $bundleRoot" -ForegroundColor DarkGray
Write-Host "  Mask   : $(-not $NoMask)" -ForegroundColor DarkGray
if ($DryRun) { Write-Host "  Mode   : DRY-RUN" -ForegroundColor Yellow }
if ($Commit) { Write-Host "  Commit : YES" -ForegroundColor DarkGray }
if ($Push)   { Write-Host "  Push   : YES (with validation)" -ForegroundColor DarkGray }
Write-Host "================================================" -ForegroundColor DarkGray

# --- Security gate: no unmasked push ---
if ($Push -and $NoMask -and -not $DryRun) {
  Write-Err "FATAL: -Push with -NoMask would export real secrets and push them to the repository."
  Write-Err "       This is a security risk. Aborting."
  Write-Err "       If you must back up unmasked credentials, use -NoMask -Commit (no push) and review the diff manually."
  exit 1
}

# --- Regression preflight: never export a stale live over newer repo work ---
# Incident 2026-11-27: live->bundle copy silently regressed committed skill
# edits because live had not been refreshed. scripts/check-export-regression.py
# fails closed on ledger-Outdated entries or dirty export-target paths.
$guardScript = Join-Path $bundleRoot "scripts\check-export-regression.py"
if (-not $Force -and -not (Test-Path $guardScript)) {
  Write-Warn "regression preflight unavailable (checker script missing) - proceeding unguarded"
} elseif (-not $Force) {
  # the guard audits the repo tree - without an explicit root it uses cwd,
  # which is wrong when the exporter runs from anywhere else (review 2026-11-30)
  $env:DEVIN_PROJECT_DIR = $bundleRoot
  $guardOut = python $guardScript 2>&1 | Out-String
  Remove-Item Env:DEVIN_PROJECT_DIR -ErrorAction SilentlyContinue
  if ($LASTEXITCODE -ne 0) {
    Write-Host $guardOut -ForegroundColor DarkGray
    if ($DryRun) {
      Write-Warn "regression hazard detected (see above) - DryRun continues, real export requires resolution or -Force"
    } else {
      Write-Err "FATAL: export would regress or destroy repo work. Resolve the hazards above or pass -Force to override."
      exit 1
    }
  }
}

# --- 1. AGENTS.md (managed block) ---
# When the live file carries the bundle markers, only the block body is
# exported; content outside the markers is user-local and never enters the repo.
Write-Step "Export AGENTS.md (consolidated rules)"
if (Test-Path $rulesSrc) {
  $exportText = Get-Content $rulesSrc -Raw -Encoding UTF8
  if ($exportText -match [regex]::Escape($MbBegin)) {
    $state = Get-ManagedBlockState $rulesSrc
    if ($state -eq 'ok') {
      $exportText = (Get-ManagedBlockBody $rulesSrc) + "`n"
    } else {
      Write-Warn "AGENTS.md managed-block markers malformed; exporting whole file"
    }
  }
  $srcNorm = $exportText -replace "`r`n", "`n"
  $dstNorm = ""
  if (Test-Path $rulesDst) { $dstNorm = (Get-Content $rulesDst -Raw -Encoding UTF8) -replace "`r`n", "`n" }
  if ($srcNorm -eq $dstNorm) {
    Write-Ok "AGENTS.md (unchanged)"
  } else {
    if ($DryRun) { Write-Skip "would copy $rulesSrc" }
    else {
      Write-FileLF $rulesDst $exportText
      Write-Ok "AGENTS.md exported"
    }
  }
} else {
  Write-Warn "AGENTS.md not found at $rulesSrc"
}

# --- 1b. Dedup AGENTS.md case variants (Windows/WSL bug workaround) ---
Write-Step "Dedup AGENTS.md case variants"
Invoke-DedupAgentsMd $devinHome "source"
Invoke-DedupAgentsMd $bundleRoot "bundle"

# --- 2. agents/ (custom subagent profiles) ---
Write-Step "Export agent profiles"
if (Test-Path $agentsSrc) {
  if (-not (Test-Path $agentsDst)) {
    if (-not $DryRun) { New-Item -ItemType Directory -Force -Path $agentsDst | Out-Null }
  }
  $agentFiles = Get-ChildItem $agentsSrc -Filter "*.md" -ErrorAction SilentlyContinue
  $agentExported = 0
  foreach ($agentFile in $agentFiles) {
    $dstFile = Join-Path $agentsDst $agentFile.Name
    $srcHash = Get-FileHash256 $agentFile.FullName
    $dstHash = Get-FileHash256 $dstFile
    if ($srcHash -eq $dstHash) {
      Write-Ok "$($agentFile.Name) (unchanged)"
    } else {
      if ($DryRun) { Write-Skip "would export $($agentFile.Name)" }
      else {
        $content = Get-Content $agentFile.FullName -Raw
        Write-FileLF $dstFile $content
        $agentExported++
      }
    }
  }
  if (-not $DryRun -and $agentExported -gt 0) { Write-Ok "exported $agentExported agent profiles" }
} else {
  Write-Warn "agents/ directory not found at $agentsSrc"
}

# --- 2b. Strip BOM from agent files (YAML frontmatter safety) ---
Write-Step "Strip BOM from agent files"
$agentFiles = Get-ChildItem $agentsDst -Filter "*.md" -ErrorAction SilentlyContinue
if ($agentFiles) {
  foreach ($af in $agentFiles) {
    Invoke-StripBom $af.FullName
  }
} else {
  Write-Skip "no agent files to check"
}
Report-Stale -src $agentsSrc -dst $agentsDst -label "agents"

# --- 3. skills/ (auto-discover ALL) ---
Write-Step "Export skills (auto-discover)"
if (Test-Path $skillsSrc) {
  if (-not (Test-Path $skillsDst)) {
    if (-not $DryRun) { New-Item -ItemType Directory -Force -Path $skillsDst | Out-Null }
  }
  $skillDirs = Get-ChildItem $skillsSrc -Directory -ErrorAction SilentlyContinue
  # Never ship Python bytecode caches inside skill dirs.
  $skillExclude = '\\__pycache__\\|\.pyc$'
  $exported = 0; $unchanged = 0; $failed = 0
  foreach ($skill in $skillDirs) {
    $src = $skill.FullName
    $dst = Join-Path $skillsDst $skill.Name
    $srcHash = Get-FolderHash $src $skillExclude
    $dstHash = Get-FolderHash $dst $skillExclude
    if ($srcHash -eq $dstHash) {
      $unchanged++
    } else {
      if ($DryRun) {
        Write-Skip "would export $($skill.Name)"
      } else {
        try {
          if (Test-Path $dst) { Remove-Item $dst -Recurse -Force }
          Copy-FilteredDir $src $dst $skillExclude
          $exported++
        } catch {
          Write-Err "$($skill.Name): $($_.Exception.Message)"
          $failed++
        }
      }
    }
  }
  Write-Ok "Skills: $exported exported, $unchanged unchanged, $failed failed (total: $($skillDirs.Count))"
  Report-Stale -src $skillsSrc -dst $skillsDst -label "skills"
} else {
  Write-Warn "skills/ directory not found at $skillsSrc"
}

# --- 4. config.json ---
Write-Step "Export config.json (model, theme, attribution — hooks stripped, source is hooks.v1.json)"
if (Test-Path $configSrc) {
  if ($DryRun) { Write-Skip "would copy config.json (mask=$(-not $NoMask))" }
  else {
    $content = Get-Content $configSrc -Raw
    $masked = Mask-JsonSecrets $content
    # Normalize absolute APPDATA paths to {{APPDATA}} placeholder for portability
    $appdataNorm = ($env:APPDATA -replace '\\', '/')
    $appdataBack = $env:APPDATA
    $masked = $masked -replace [regex]::Escape($appdataNorm), '{{APPDATA}}'
    $masked = $masked -replace [regex]::Escape($appdataBack), '{{APPDATA}}'
    # hooks.v1.json is the single authored source; live config hooks are a
    # rendered artifact and must not round-trip back into the bundle.
    try {
      $cfgObj = $masked | ConvertFrom-Json
      $cfgChanged = $false
      if ($null -ne $cfgObj.hooks) {
        $cfgObj.hooks = [PSCustomObject]@{}
        $cfgChanged = $true
      }
      # Live parent model is a local preference; the bundle ships the
      # default_parent_model declared in data/bundle-models.json.
      $modelsFile = Join-Path $bundleRoot "data\bundle-models.json"
      if ((Test-Path $modelsFile) -and $null -ne $cfgObj.agent) {
        $defaultParent = (Get-Content $modelsFile -Raw | ConvertFrom-Json).default_parent_model
        if ($defaultParent -and $cfgObj.agent.model -ne $defaultParent) {
          $cfgObj.agent.model = $defaultParent
          $cfgChanged = $true
        }
      }
      if ($cfgChanged) {
        $masked = ($cfgObj | ConvertTo-Json -Depth 10) -replace "`r`n", "`n"
      }
    } catch {
      Write-Warn "config.json normalization skipped (unparseable JSON)"
    }
    Write-FileLF $configDst $masked
    if ($masked -ne $content) { Write-Ok "config.json exported (org_id MASKED, paths normalized to {{APPDATA}})" }
    else { Write-Ok "config.json exported" }
  }
} else {
  Write-Warn "config.json not found at $configSrc"
}

# --- 5. scripts/ (hook Python scripts) ---
Write-Step "Export scripts/ (hook scripts)"
$scriptCount = Copy-DirRecursive -src $scriptsSrc -dst $scriptsDst -label "scripts/"
if ($scriptCount -eq 0 -and -not (Test-Path $scriptsSrc)) {
  Write-Warn "scripts/ not found at $scriptsSrc"
}
Report-Stale -src $scriptsSrc -dst $scriptsDst -label "scripts"

# --- 5a. data/ (model context windows and thresholds) ---
Write-Step "Export data/ (model context windows)"
$dataCount = Copy-DirRecursive -src $dataSrc -dst $dataDst -label "data/"
if ($dataCount -eq 0 -and -not (Test-Path $dataSrc)) {
  Write-Warn "data/ not found at $dataSrc"
}
Report-Stale -src $dataSrc -dst $dataDst -label "data"

# --- 6. mcp_config.json ---
Write-Step "Export mcp_config.json (MCP servers)"
if (Test-Path $mcpSrc) {
  if ($DryRun) { Write-Skip "would copy mcp_config.json (mask=$(-not $NoMask))" }
  else {
    $content = Get-Content $mcpSrc -Raw
    $masked = Mask-JsonSecrets $content
    Write-FileLF $mcpDst $masked
    if ($masked -ne $content) { Write-Ok "mcp_config.json exported (tokens MASKED)" }
    else { Write-Ok "mcp_config.json exported" }
  }
} else {
  Write-Skip "mcp_config.json not found at $mcpSrc (no MCP servers configured)"
}

# --- 7. credentials.toml ---
Write-Step "Export credentials.toml (API keys)"
if (Test-Path $credsSrc) {
  if ($DryRun) {
    Write-Skip "would copy credentials.toml (mask=$(-not $NoMask))"
  } else {
    $content = Get-Content $credsSrc -Raw
    $masked = Mask-TomlSecrets $content
    Write-FileLF $credsDst $masked
    if (-not $NoMask) {
      Write-Ok "credentials.toml exported (ALL values MASKED — use -NoMask for real secrets)"
    } else {
      Write-Warn "credentials.toml exported with REAL SECRETS — do NOT push to public repo"
    }
  }
} else {
  Write-Skip "credentials.toml not found at $credsSrc"
}

# --- 7b. docs/ (bundle documentation; lands dissolved under .devin/) ---
Write-Step "Export docs/ (bundle documentation)"
$docsCount = 0
if (Test-Path $docsSrc) {
  $docsCount += Copy-TopFiles      -src $docsSrc -dst (Join-Path $devinDst "docs") -label "docs top-level"
  $docsCount += Copy-DirRecursive -src (Join-Path $docsSrc "plans")     -dst (Join-Path $devinDst "plans")     -label "docs/plans"
  $docsCount += Copy-DirRecursive -src (Join-Path $docsSrc "templates") -dst (Join-Path $devinDst "templates") -label "docs/templates"
}
if ($docsCount -eq 0 -and -not (Test-Path $docsSrc)) {
  Write-Warn "docs/ not found at $docsSrc"
}

# --- 8. Summary ---
Write-Step "Summary"
$componentCount = 0
foreach ($p in @($rulesDst, $agentsDst, $skillsDst, $configDst, $scriptsDst, $mcpDst, $credsDst, $devinDst)) {
  if (Test-Path $p) { $componentCount++ }
}
Write-Host "    Components in bundle: $componentCount / 8"

if ($script:Warnings.Count -gt 0) {
  Write-Host "    Warnings: $($script:Warnings.Count)" -ForegroundColor Yellow
}

# --- 9. Pre-push validation ---
function Invoke-Validation {
  Write-Step "Pre-push validation"
  $errors = @()

  # Validate JSON files
  $jsonFiles = @($configDst, $mcpDst) | Where-Object { Test-Path $_ }
  foreach ($jf in $jsonFiles) {
    if (Test-JsonFile $jf) {
      Write-Ok "$([System.IO.Path]::GetFileName($jf)) — valid JSON"
    } else {
      Write-Err "$([System.IO.Path]::GetFileName($jf)) — INVALID JSON"
      $errors += "Invalid JSON: $jf"
    }
  }

  # Validate Python syntax in scripts/
  if (Test-Path $scriptsDst) {
    $pyFiles = Get-ChildItem $scriptsDst -Filter "*.py" -Recurse
    foreach ($pf in $pyFiles) {
      if (Test-PythonSyntax $pf.FullName) {
        Write-Ok "$($pf.Name) — valid Python"
      } else {
        Write-Err "$($pf.Name) — INVALID Python syntax"
        $errors += "Invalid Python: $($pf.FullName)"
      }
    }
  }

  # Validate AGENTS.md exists and is non-empty
  if (-not (Test-Path $rulesDst) -or (Get-Item $rulesDst).Length -eq 0) {
    Write-Err "AGENTS.md — missing or empty"
    $errors += "AGENTS.md missing or empty"
  } else {
    Write-Ok "AGENTS.md — present and non-empty"
  }

  # Run full repo audit and test suite before push (Rule 5: no push without green)
  # audit.py walks "." and reads manifest.json relative to cwd -- it must
  # run inside bundleRoot or it audits the caller's directory.
  if ($Push) {
    Push-Location $bundleRoot
    try {
      Write-Step "Running audit.py"
      python audit.py | Out-Host
      $auditExit = $LASTEXITCODE
      if ($auditExit -ne 0) {
        Write-Err "audit.py failed (exit $auditExit)"
        $errors += "audit.py failed"
      } else {
        Write-Ok "audit.py passed"
      }

      Write-Step "Running pytest"
      # no path arg: pytest.ini testpaths=tests is the CI suite; "." would
      # sweep extensions/ integration tests that hard-fail without a live env
      python -m pytest -q | Out-Host
      $pytestExit = $LASTEXITCODE
      if ($pytestExit -ne 0) {
        Write-Err "pytest failed (exit $pytestExit)"
        $errors += "pytest failed"
      } else {
        Write-Ok "pytest passed"
      }
    } finally {
      Pop-Location
    }
  }

  if ($errors.Count -gt 0) {
    Write-Err "Validation FAILED with $($errors.Count) error(s). Aborting commit/push."
    foreach ($e in $errors) { Write-Host "      - $e" -ForegroundColor Red }
    return $false
  }
  Write-Ok "All validations passed"
  return $true
}

# --- 10. Git commit + push ---
if ($Commit -or $Push) {
  if ($DryRun) {
    Write-Step "Git (dry-run)"
    Write-Skip "would stage export paths && commit"
    if ($Push) { Write-Skip "would validate && git push" }
  } else {
    # Validate before committing
    $valid = Invoke-Validation
    if (-not $valid) {
      Write-Err "Validation failed — aborting commit/push. Fix errors and re-run."
      exit 1
    }

    Write-Step "Git commit"
    Push-Location $bundleRoot
    $prevEAP = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
      # Stage only paths export.ps1 can write -- staging the whole tree
      # would sweep unrelated working-tree changes into the generated commit.
      # NOTE: docs land dissolved under .devin/{docs,plans,templates}, not docs/.
      $exportPaths = @("AGENTS.md","agents","skills","config.json","hooks.v1.json","scripts","data","mcp_config.json","credentials.toml",".devin/docs",".devin/plans",".devin/templates","export.sh","export.ps1")
      $exportPaths = @($exportPaths | Where-Object { Test-Path (Join-Path $bundleRoot $_) })
      $addOut = git add -- $exportPaths 2>&1
      if ($LASTEXITCODE -ne 0) { Write-Err "git add failed: $addOut" }
      $status = git status --porcelain -- $exportPaths
      if ($status) {
        $date = Get-Date -Format "yyyy-MM-dd"
        $skillCount = if (Test-Path $skillsDst) { (Get-ChildItem $skillsDst -Directory).Count } else { 0 }
        $commitMsg = @"
export: refresh devin bundle ($date)

Skills: $skillCount total
Config: AGENTS.md, agents/, config.json, scripts/, data/, mcp_config.json, credentials.toml, .devin/{docs,plans,templates}
Masked: $(-not $NoMask)
"@
        $commitOut = git commit -m $commitMsg 2>&1
        if ($LASTEXITCODE -ne 0) {
          Write-Err "git commit failed: $commitOut"
        } else {
          Write-Ok "committed ($skillCount skills, full config)"

          if ($Push) {
            Write-Step "Git push"
            $pushResult = git push 2>&1
            $pushExit = $LASTEXITCODE
            if ($pushExit -eq 0) {
              Write-Ok "pushed"
            } else {
              Write-Err "push failed (exit $pushExit)"
              Write-Host "      $pushResult" -ForegroundColor Red
            }
          }
        }
      } else {
        Write-Ok "nothing to commit (bundle already up to date)"
      }
    } finally {
      $ErrorActionPreference = $prevEAP
      Pop-Location
    }
  }
}

if ($DryRun) {
  Write-Host "`nDry-run complete. Re-run without -DryRun to apply." -ForegroundColor Yellow
} else {
  # Regression guard (2026-11-27 incident): export copies live->repo, so when
  # live lags behind repo HEAD it silently reverts committed improvements in
  # the working tree. Surface any tracked file that now differs from HEAD.
  if (-not $DryRun) {
    $regressed = git status --porcelain 2>$null | Where-Object { $_ -match '^\s*M |^M ' }
    if ($regressed) {
      Write-Warn "tracked files differ from git HEAD after export:"
      $regressed | Select-Object -First 10 | ForEach-Object { Write-Host "      $_" -ForegroundColor Yellow }
      Write-Host "      If live was stale, export just regressed committed work: review with 'git diff'," -ForegroundColor Yellow
      Write-Host "      restore with 'git checkout -- <path>', then sync live before exporting." -ForegroundColor Yellow
    }
  }

  Write-Host "`nExport complete." -ForegroundColor Green
  if (-not $Commit -and -not $Push) {
    Write-Host "  Tip: run with -Commit -Push to commit and push in one step." -ForegroundColor DarkGray
  }
  if (-not $NoMask) {
    Write-Host "  Note: secrets are MASKED. Use -NoMask to export real credentials." -ForegroundColor DarkGray
  }
}
