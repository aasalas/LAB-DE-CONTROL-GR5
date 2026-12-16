# (Adaptado a infografias: la referencia va dentro del prompt como REFPATH.) Lanza un agy por prompt de prompts.json, en paralelo, cada uno con SU imagen de referencia
# ("ref"), y copia cada imagen como <id>_argon.<ext>. Variante de la plantilla de EA (26-11) con referencia por prompt.
# Uso: pwsh -NoProfile -File argon.ps1 [id1 id2 ...]   (desde esta carpeta; sin ids corre todos)
$ErrorActionPreference = 'Stop'
$aqui = $PSScriptRoot
$agy = Join-Path $env:LOCALAPPDATA 'agy\bin\agy.exe'
# 01-12-2026: agy ya no reconoce 'gemini-4-argon-high'; Argon aparece como 'gemini-pro-orchestrator-argon' (ver `agy models`)
$modelo = if ($env:AGY_MODELO) { $env:AGY_MODELO } else { 'gemini-pro-orchestrator-argon' }
$prompts = (Get-Content (Join-Path $aqui 'prompts.json') -Raw | ConvertFrom-Json).prompts
$procs = @()
foreach ($p in $prompts.PSObject.Properties) {
    if ($args.Count -and ($args -notcontains $p.Name)) { continue }
    $ref = Join-Path $aqui $p.Value.ref
    $txt = $p.Value.prompt.Replace('REFPATH', $ref)
    $out = Join-Path $aqui "$($p.Name)_resp.txt"
    $procs += [pscustomobject]@{ Id = $p.Name; Out = $out; P = Start-Process -FilePath $agy -PassThru -NoNewWindow -WorkingDirectory $aqui `
        -RedirectStandardOutput $out -RedirectStandardError "$out.err" `
        -ArgumentList @('-p', "`"$($txt -replace '"', "'")`"", '--agent', 'claude-helper-image', '--model', $modelo,
            '--output-format', 'text', '--print-timeout', '420s', '--add-dir', "`"$aqui`"") }
}
$procs | ForEach-Object { $_.P.WaitForExit() }
foreach ($j in $procs) {
    $t = Get-Content $j.Out -Raw -ErrorAction SilentlyContinue
    $m = [regex]::Matches("$t", '[A-Za-z]:\\[^`\)\]\r\n]*?\.(png|jpg|jpeg|webp)')
    if ($m.Count) {
        $src = $m[$m.Count - 1].Value
        $ext = [IO.Path]::GetExtension($src)
        Copy-Item -LiteralPath $src (Join-Path $aqui "$($j.Id)_argon$ext")
        "$($j.Id): ok <- $src"
    } else { "$($j.Id): SIN IMAGEN" }
}
