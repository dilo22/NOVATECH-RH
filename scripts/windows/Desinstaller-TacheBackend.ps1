[CmdletBinding(SupportsShouldProcess = $true, ConfirmImpact = 'High')]
param(
    [ValidatePattern('^[\p{L}\p{N} ._-]{1,100}$')]
    [string]$TaskName = 'NOVATECH RH - Backend'
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'TacheBackend.Commun.ps1')

$definition = Get-NovaTaskDefinition -TaskName $TaskName
if (-not $PSCmdlet.ShouldProcess($TaskName,
        'Supprimer uniquement la definition de tache arretee, sans arreter de processus')) {
    return
}

$folder = Get-NovaSchedulerRoot
$task = Get-NovaExistingTask -Folder $folder -TaskName $TaskName
if ($null -eq $task) {
    Write-Output 'Tache absente : aucune modification.'
    return
}

[xml]$xml = $task.Xml
$ns = New-Object System.Xml.XmlNamespaceManager($xml.NameTable)
$ns.AddNamespace('t', 'http://schemas.microsoft.com/windows/2004/02/mit/task')
$owner = $xml.SelectSingleNode('/t:Task/t:Principals/t:Principal/t:UserId', $ns)
$description = $xml.SelectSingleNode('/t:Task/t:RegistrationInfo/t:Description', $ns)
$command = $xml.SelectSingleNode('/t:Task/t:Actions/t:Exec/t:Command', $ns)
$arguments = $xml.SelectSingleNode('/t:Task/t:Actions/t:Exec/t:Arguments', $ns)
$directory = $xml.SelectSingleNode('/t:Task/t:Actions/t:Exec/t:WorkingDirectory', $ns)
if ($null -eq $owner -or $null -eq $description -or $null -eq $command -or
        $null -eq $arguments -or $null -eq $directory -or
        $owner.InnerText -ne $definition.SID -or
        $description.InnerText -ne $definition.Description -or
        $command.InnerText -ne $definition.PowerShell -or
        $arguments.InnerText -ne $definition.Arguments -or
        $directory.InnerText -ne $definition.Root) {
    throw 'La tache ne correspond pas au projet et au compte actuels : suppression refusee.'
}

# TASK_STATE_QUEUED=2, TASK_STATE_RUNNING=4. Refuser aussi un etat inconnu.
if ($task.State -notin @(1, 3)) {
    throw 'La tache est active, en attente ou dans un etat inconnu : aucun arret ni suppression.'
}
$null = $folder.DeleteTask($TaskName, 0)
Write-Output 'Definition supprimee. Aucun processus ni fichier du projet arrete ou supprime.'
