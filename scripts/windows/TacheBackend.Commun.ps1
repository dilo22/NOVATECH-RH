# Definitions partagees uniquement : aucun appel au Planificateur ni lancement.
Set-StrictMode -Version Latest

function Get-NovaTaskDefinition {
    param(
        [Parameter(Mandatory = $true)]
        [ValidatePattern('^[\p{L}\p{N} ._-]{1,100}$')]
        [string]$TaskName,
        [switch]$VerifierFichiers
    )

    if ($env:OS -ne 'Windows_NT') {
        throw 'Ce script exige Windows.'
    }
    $root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..')).ProviderPath
    $python = Join-Path $root '.venv\Scripts\python.exe'
    $wrapper = Join-Path $root 'scripts\windows\Executer-Backend.ps1'
    $powershell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    if ($VerifierFichiers) {
        foreach ($required in @($python, $wrapper, $powershell,
                (Join-Path $root 'backend\lancement_backend.py'),
                (Join-Path $root '.env.backend'))) {
            if (-not (Test-Path -LiteralPath $required -PathType Leaf)) {
                throw ('Prerequis absent : ' + $required)
            }
        }
    }
    $identity = [System.Security.Principal.WindowsIdentity]::GetCurrent()
    $sid = $identity.User.Value
    $description = 'NOVATECH-RH backend; racine=' + $root + '; compte=' + $sid
    $arguments = '-NoLogo -NoProfile -NonInteractive -WindowStyle Hidden -File "' + $wrapper + '"'
    $escape = { param([string]$Value) [System.Security.SecurityElement]::Escape($Value) }
    $rootXml = & $escape $root
    $sidXml = & $escape $sid
    $accountXml = & $escape $identity.Name
    $descriptionXml = & $escape $description
    $powershellXml = & $escape $powershell
    $argumentsXml = & $escape $arguments
    $xml = @"
<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Author>$accountXml</Author><Description>$descriptionXml</Description></RegistrationInfo>
  <Triggers><LogonTrigger><Enabled>true</Enabled><UserId>$sidXml</UserId></LogonTrigger></Triggers>
  <Principals><Principal id="Utilisateur"><UserId>$sidXml</UserId><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>false</AllowHardTerminate>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled><Hidden>true</Hidden><WakeToRun>false</WakeToRun>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <RestartOnFailure><Interval>PT1M</Interval><Count>3</Count></RestartOnFailure>
  </Settings>
  <Actions Context="Utilisateur"><Exec><Command>$powershellXml</Command><Arguments>$argumentsXml</Arguments><WorkingDirectory>$rootXml</WorkingDirectory></Exec></Actions>
</Task>
"@
    [PSCustomObject]@{
        TaskName = $TaskName
        Root = $root
        Python = $python
        Wrapper = $wrapper
        PowerShell = $powershell
        Arguments = $arguments
        Account = $identity.Name
        SID = $sid
        Description = $description
        Xml = $xml
    }
}

function Get-NovaSchedulerRoot {
    # Acces local seulement, sans identifiants ni elevation.
    $service = New-Object -ComObject 'Schedule.Service'
    $service.Connect()
    $service.GetFolder('\')
}

function Get-NovaExistingTask {
    param($Folder, [string]$TaskName)
    try {
        $Folder.GetTask($TaskName)
    }
    catch {
        $failure = $_.Exception
        while ($null -ne $failure.InnerException) { $failure = $failure.InnerException }
        if ($failure.HResult -eq -2147024894) { return $null } # ERROR_FILE_NOT_FOUND
        throw 'Lecture du Planificateur refusee ou indisponible ; aucune modification.'
    }
}
