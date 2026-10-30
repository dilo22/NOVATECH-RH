[CmdletBinding(SupportsShouldProcess = $true, ConfirmImpact = 'High')]
param(
    [ValidatePattern('^[\p{L}\p{N} ._-]{1,100}$')]
    [string]$TaskName = 'NOVATECH RH - Backend',
    [switch]$AfficherDefinition
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'TacheBackend.Commun.ps1')

$definition = Get-NovaTaskDefinition -TaskName $TaskName -VerifierFichiers
if ($AfficherDefinition) {
    $definition.Xml
    return
}

if (-not $PSCmdlet.ShouldProcess($TaskName,
        'Creer la tache de connexion utilisateur, sans demarrage immediat')) {
    $definition | Select-Object TaskName, Account, Root, Python
    return
}

$folder = Get-NovaSchedulerRoot
if ($null -ne (Get-NovaExistingTask -Folder $folder -TaskName $TaskName)) {
    throw 'Une tache de ce nom existe deja : aucun remplacement autorise.'
}
try {
    # TASK_CREATE=2 (jamais UPDATE), TASK_LOGON_INTERACTIVE_TOKEN=3.
    # Le compte et le SID sont ceux du processus appelant, sans mot de passe.
    $null = $folder.RegisterTask($TaskName, $definition.Xml, 2,
        $definition.SID, $null, 3, $null)
}
catch {
    throw 'Creation de tache refusee ou echouee : aucun remplacement ni elevation tente.'
}
Write-Output ('Tache creee pour ' + $definition.Account + '. Aucun demarrage demande. Prochain declenchement : ouverture de session.')
