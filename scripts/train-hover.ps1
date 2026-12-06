[CmdletBinding()]
param(
    [string]$TrainerPath,
    [string]$EditorPath = $env:UNITY_EDITOR,
    [switch]$InEditor,
    [ValidateSet('Hover', 'RecoveryV2', 'RecoveryV3', 'RecoveryV4')][string]$Task = 'Hover',
    [switch]$DryRun,
    [switch]$CheckReady,
    [string]$ResultsDir,
    [ValidatePattern('^[A-Za-z0-9][A-Za-z0-9_.-]*$')][string]$RunId,
    [switch]$NewRun
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot 'unity-project-lock.ps1')
if ($DryRun -and $CheckReady) { throw 'Choose -DryRun for selection or -CheckReady for readiness checks.' }
$project = Join-Path $root 'unity\HoverSchool'
$artifactDir = Join-Path $root 'artifacts\unity'
$tasks = @{
    Hover = @('F450Hover', 'DroneTraining', 'f450-hover-', 'f450-hover.yaml', 'HoverSchool.Editor.ProjectSetup.BuildDroneTraining')
    RecoveryV2 = @('F450RecoveryV2', 'DroneRecoveryTraining', 'f450-recovery-v2-', 'f450-recovery-v2.yaml', 'HoverSchool.Editor.RecoveryTrainingBuilder.Build')
    RecoveryV3 = @('F450RecoveryV3', 'DroneRecoveryV3Training', 'f450-recovery-v3-', 'f450-recovery-v3.yaml', 'HoverSchool.Editor.RecoveryTrainingBuilder.BuildV3')
    RecoveryV4 = @('F450RecoveryV4', 'DroneRecoveryV4Training', 'f450-recovery-v4-', 'f450-recovery-v4.yaml', 'HoverSchool.Editor.RecoveryV4Builder.Build')
}
$behaviorName, $sceneName, $runPrefix, $configName, $buildMethod = $tasks[$Task]
$rememberResults = $PSBoundParameters.ContainsKey('ResultsDir')
$locationFile = Join-Path $artifactDir 'hover-results-path.txt'
if (!$ResultsDir -and (Test-Path -LiteralPath $locationFile)) {
    $ResultsDir = (Get-Content -LiteralPath $locationFile -Raw).Trim()
    if (!(Test-Path -LiteralPath $ResultsDir -PathType Container)) {
        throw "The saved results folder is unavailable: $ResultsDir. Supply -ResultsDir to choose another folder."
    }
}
if (!$ResultsDir) { $ResultsDir = Join-Path $artifactDir 'results' }
$ResultsDir = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($ResultsDir)
if ($NewRun -and $RunId) { throw 'Use -NewRun for a fresh run or -RunId to resume an existing run.' }
$null = New-Item -ItemType Directory -Force -Path $artifactDir
$log = Join-Path $artifactDir "build-$sceneName.log"
$player = Join-Path $artifactDir "build\$sceneName.exe"
if (!$EditorPath) {
    $version = ((Get-Content "$project\ProjectSettings\ProjectVersion.txt" -TotalCount 1) -split ': ')[1]
    $EditorPath = Join-Path ${env:ProgramFiles} "Unity\Hub\Editor\$version\Editor\Unity.exe"
}
if (!$TrainerPath) {
    $localTrainer = Join-Path $root 'training\unity\.venv\Scripts\mlagents-learn.exe'
    if (Test-Path -LiteralPath $localTrainer) { $TrainerPath = $localTrainer }
}
if (!$TrainerPath) { throw 'Set up the locked training/unity environment with uv sync --project training/unity --locked.' }
$python = Join-Path (Split-Path -Parent $TrainerPath) 'python.exe'
if (!(Test-Path -LiteralPath $python)) { throw "Could not find the trainer's Python interpreter at $python." }
$resumeArguments = @()
$saved = $null
if ($DryRun) { Write-Host 'DRY RUN: inspect selection only; no build or trainer will start.' }
if (!$NewRun -and (Test-Path -LiteralPath $ResultsDir)) {
    $runs = Get-ChildItem -LiteralPath $ResultsDir -Directory | Where-Object {
        if ($RunId) { $_.Name -eq $RunId } else { $_.Name -like "$runPrefix*" }
    }
    $candidates = foreach ($dir in $runs) {
        $behavior = Join-Path $dir.FullName $behaviorName
        if (!(Test-Path -LiteralPath (Join-Path $behavior 'checkpoint.pt') -PathType Leaf)) { continue }
        foreach ($file in (Get-ChildItem -LiteralPath $behavior -File -Filter "$behaviorName-*.pt")) {
            if ($file.Name -match ('^' + [regex]::Escape($behaviorName) + '-(\d+)\.pt$')) {
                [pscustomobject]@{ Run = $dir.Name; Step = [long]$Matches[1]; Time = $file.LastWriteTimeUtc }
            }
        }
    }
    $saved = $candidates | Sort-Object -Property Time,Step -Descending | Select-Object -First 1
}
if ($saved) {
    $run = $saved.Run
    $resumeArguments = @('--resume')
    Write-Host "Resuming $run from its checkpoint (last numbered save: $($saved.Step) steps)."
} elseif ($RunId) {
    throw "No resumable $behaviorName checkpoint found for $RunId under $ResultsDir."
} else {
    $run = $runPrefix + (Get-Date -Format 'yyyyMMdd-HHmmss-fff')
    Write-Host "Selected fresh run $run in $ResultsDir."
}
$config = Join-Path $root "configs\unity\$configName"
if ($DryRun) {
    [pscustomobject]@{ Task=$Task; Behavior=$behaviorName; Scene=$sceneName; Config=$config; Run=$run; Resume=[bool]$saved; Results=$ResultsDir } | ConvertTo-Json
    exit 0
}
if (!$InEditor) {
    if (Test-UnityProjectOpen -ProjectPath $project) {
        $editorLauncher = if ($Task -eq 'Hover') { 'Train-In-Unity.cmd' } else { 'Train-Recovery-In-Unity.cmd' }
        $editorInstruction = if ($Task -in @('RecoveryV2', 'RecoveryV3')) {
            ".\scripts\train-hover.ps1 -Task $Task -InEditor"
        } else { $editorLauncher }
        throw "This Unity project is already open. To train in the open Editor, run $editorInstruction, wait for Listening, then press Play in $sceneName. To build a standalone player, close this project in Unity and run this launcher again. No build or training has started."
    }
    if (!(Test-Path -LiteralPath $EditorPath -PathType Leaf)) { throw "Unity Editor was not found: $EditorPath" }
}
if ($CheckReady) {
    $mode = if ($InEditor) { 'Unity Editor (no player build)' } else { 'Standalone player build' }
    Write-Host "Ready: $Task / $mode. No build or training has started."
    exit 0
}
$playerArguments = @()
if ($InEditor) {
    Write-Host "Open $project in Unity, then open Assets/HoverSchool/Scenes/$sceneName.unity. Press Play when the trainer says Listening."
} else {
    Write-Host "Building $sceneName. The first build can take several minutes."
    $arguments = @('-batchmode', '-nographics', '-quit', '-projectPath', ('"' + $project + '"'),
        '-executeMethod', $buildMethod, '-logFile', ('"' + $log + '"'))
    $build = Start-Process $EditorPath -ArgumentList $arguments -WindowStyle Hidden -Wait -PassThru
    if ($build.ExitCode -ne 0 -or !(Test-Path -LiteralPath $player)) {
        if (Test-Path -LiteralPath $log) { Get-Content -LiteralPath $log -Tail 10 }
        throw "Unity build failed. See $log"
    }
    $playerArguments = @("--env=$player")
}
if ($rememberResults) {
    [void][IO.Directory]::CreateDirectory($ResultsDir)
    [IO.File]::WriteAllText($locationFile, $ResultsDir)
}
Write-Host 'Press Ctrl+C here to save and stop training.'
& $python (Join-Path $root 'training\unity\train_with_hud.py') $config @playerArguments @resumeArguments "--run-id=$run" "--results-dir=$ResultsDir" --torch-device=cpu --seed=42
exit $LASTEXITCODE
