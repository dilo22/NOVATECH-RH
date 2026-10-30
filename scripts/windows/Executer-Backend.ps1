# Action de la tache : ne pas lancer ce script avant autorisation de bascule.
[CmdletBinding()]
param()
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

try {
    $root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..')).ProviderPath
    $python = Join-Path $root '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
        throw 'Virtualenv absent.'
    }
    # -Wait maintient la tache Running pendant toute la vie du backend.
    # Aucun secret, --reload, identifiant ETL ou option reseau externe.
    $backendProcess = Start-Process -FilePath $python `
        -ArgumentList @('-B', '-m', 'backend.lancement_backend', 'start') `
        -WorkingDirectory $root -WindowStyle Hidden -Wait -PassThru
    exit $backendProcess.ExitCode
}
catch {
    [Console]::Error.WriteLine('Echec du lanceur Windows : ' + $_.Exception.GetType().Name)
    exit 1
}
