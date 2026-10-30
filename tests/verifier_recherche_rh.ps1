# Client manuel local, sans modification de donnees, sans effectif attendu.
$ErrorActionPreference = 'Stop'
$questionsRH = @(
    'Quels salaries travaillent en Informatique et possedent la competence SQL ?',
    'Combien de salaries en CDI travaillent en Finance ?',
    'Quels salaries possedent SQL au niveau 4 ou superieur ?',
    'Combien de salaries du departement Maintenance ont suivi une formation ?',
    'Quels salaries travaillent a Toulon et possedent Python ?',
    'Combien de salaries en CDI possedent la competence Logistique ?'
)
foreach ($questionRH in $questionsRH) {
    $corpsRH = @{ question = $questionRH } | ConvertTo-Json -Compress
    $resultatRH = Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8000/api/assistant/question' `
        -ContentType 'application/json; charset=utf-8' -Body ([System.Text.Encoding]::UTF8.GetBytes($corpsRH)) `
        -TimeoutSec 30
    if ($resultatRH.modele -ne 'PostgreSQL') {
        throw "Question refusee ou mauvaise source : $questionRH / $($resultatRH.reponse)"
    }
    Write-Output $questionRH
    Write-Output $resultatRH.reponse
    Write-Output ''
}
