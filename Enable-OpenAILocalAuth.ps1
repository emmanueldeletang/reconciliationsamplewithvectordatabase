#Requires -Modules Az.Accounts, Az.CognitiveServices, Az.Resources

<#
.SYNOPSIS
Enables API-key authentication and adds securityControl=Ignore to an Azure AI account.
.DESCRIPTION
Signs in using a device code in Microsoft Edge InPrivate. Existing tags are preserved.
Enter the code displayed in the terminal into the InPrivate browser window.
InPrivate isolates browser cookies, not the Azure PowerShell token cache.
The securityControl tag is metadata; it does not itself override Azure Policy.
.EXAMPLE
.\Enable-OpenAILocalAuth.ps1 -WhatIf
#>
[CmdletBinding(SupportsShouldProcess)]
param(
    [ValidateNotNullOrEmpty()]
    [string]$ResourceGroupName = 'application',

    [ValidateNotNullOrEmpty()]
    [string]$Name = 'opeanaiemdel',

    [ValidateNotNullOrEmpty()]
    [string]$SubscriptionId
)

$ErrorActionPreference = 'Stop'

$edgePath = @(
    "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe"
    "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe"
    "$env:LOCALAPPDATA\Microsoft\Edge\Application\msedge.exe"
) | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1

if (-not $edgePath) {
    throw 'Microsoft Edge was not found. Install Edge to sign in using an InPrivate window.'
}

Write-Host 'Enter the device code shown below into the Microsoft Edge InPrivate window.'
Start-Process -FilePath $edgePath -ArgumentList '--inprivate', 'https://microsoft.com/devicelogin' -WhatIf:$false

$loginParameters = @{
    UseDeviceAuthentication = $true
    Force = $true
    Scope = 'Process'
    WhatIf = $false
}
if ($SubscriptionId) {
    $loginParameters.Subscription = $SubscriptionId
}
Connect-AzAccount @loginParameters | Out-Null

$account = Get-AzCognitiveServicesAccount -ResourceGroupName $ResourceGroupName -Name $Name

if ($PSCmdlet.ShouldProcess($account.Id, 'Add securityControl=Ignore and enable local (API-key) authentication')) {
    Update-AzTag -ResourceId $account.Id -Tag @{ securityControl = 'Ignore' } -Operation Merge | Out-Null
    Set-AzCognitiveServicesAccount -ResourceGroupName $ResourceGroupName -Name $Name -DisableLocalAuth $false | Out-Null

    $updated = Get-AzCognitiveServicesAccount -ResourceGroupName $ResourceGroupName -Name $Name
    if ($updated.DisableLocalAuth -ne $false -or $updated.Tags['securityControl'] -cne 'Ignore') {
        throw "The requested authentication setting and tag could not be verified on '$Name'."
    }
    $updated
}
