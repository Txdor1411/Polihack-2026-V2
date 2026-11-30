param(
    [ValidateSet('Open', 'Setup', 'Build')]
    [string]$Action = 'Open',
    [string]$EditorPath = $env:UNITY_EDITOR
)

$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
$projectPath = Join-Path $repoRoot 'unity\HoverSchool'
$versionFile = Join-Path $projectPath 'ProjectSettings\ProjectVersion.txt'
$versionLine = Get-Content -LiteralPath $versionFile | Where-Object { $_ -match '^m_EditorVersion:' }
$editorVersion = ($versionLine -split ': ', 2)[1]
if (-not $EditorPath) {
    $EditorPath = Join-Path ${env:ProgramFiles} "Unity\Hub\Editor\$editorVersion\Editor\Unity.exe"
}
if (-not (Test-Path -LiteralPath $EditorPath -PathType Leaf)) {
    throw "Unity $editorVersion was not found. Install it in Unity Hub or pass -EditorPath / set UNITY_EDITOR."
}
$unityArguments = @('-projectPath', ('"' + $projectPath + '"'))
if ($Action -eq 'Open') {
    Start-Process -FilePath $EditorPath -ArgumentList $unityArguments
    exit 0
}

$logDirectory = Join-Path $repoRoot 'artifacts\unity'
New-Item -ItemType Directory -Force -Path $logDirectory | Out-Null
$logPath = Join-Path $logDirectory ($Action.ToLowerInvariant() + '.log')
$method = if ($Action -eq 'Build') { 'BuildConnectionCheck' } else { 'EnsureConnectionCheckScene' }
$unityArguments += @('-batchmode', '-nographics', '-quit', '-executeMethod', "HoverSchool.Editor.ProjectSetup.$method", '-logFile', ('"' + $logPath + '"'))
Write-Output "Running Unity $editorVersion $Action. Log: $logPath"
$editorProcess = Start-Process -FilePath $EditorPath -ArgumentList $unityArguments -WindowStyle Hidden -Wait -PassThru
if ($editorProcess.ExitCode -ne 0) {
    Get-Content -LiteralPath $logPath -Tail 60
    throw "Unity $Action failed with exit code $($editorProcess.ExitCode). Close any editor already using this project, and inspect $logPath."
}
Write-Output "Unity $Action completed. Log: $logPath"
