# One-time: create the GlowOps multi-tenant Intune app in YOUR Entra tenant.
# Customers still get their own app/consent later — this is only the OAuth doorway.
# Requires Azure CLI: https://learn.microsoft.com/cli/azure/install-azure-cli
# Run:  pwsh -File scripts/bootstrap-glowops-intune-app.ps1

$ErrorActionPreference = "Stop"
$PublicUrl = if ($env:GLOWOPS_PUBLIC_URL) { $env:GLOWOPS_PUBLIC_URL.TrimEnd("/") } else { "https://getglowop.com" }
$DisplayName = "GlowOps Intune"
$Graph = "00000003-0000-0000-c000-000000000000"

# Application roles
$AppDeviceRead = "2f51be20-0bb4-4fed-bf7b-db946066c75e"
$AppDevicePriv = "5b07b0dd-2377-4e44-a38d-703f09a0dc3c"
$AppAppsRw = "78145de6-330d-4800-a6ce-494ff2d33d07"
# Delegated scopes
$DelAppRw = "bdfbf15f-ee85-4955-8675-146e8e5296b5"
$DelRoleAssign = "84bccea3-f856-4a8a-967b-dbe0a3d53a64"
$DelOrgRead = "4908d5b9-3fb2-4b1e-9336-1888b7937185"

if (-not (Get-Command az -ErrorAction SilentlyContinue)) {
  Write-Error "Install Azure CLI first: https://aka.ms/installazurecliwindows"
  exit 1
}

Write-Host "Signing in to Azure (browser)…"
az login --only-show-errors | Out-Null

$existing = az ad app list --display-name $DisplayName --query "[0].appId" -o tsv 2>$null
if ($existing) {
  Write-Host "Reusing existing app $existing ($DisplayName)"
  $appId = $existing.Trim()
  $objectId = (az ad app show --id $appId --query id -o tsv).Trim()
} else {
  Write-Host "Creating $DisplayName…"
  $created = az ad app create `
    --display-name $DisplayName `
    --sign-in-audience AzureADMultipleOrgs `
    --web-redirect-uris `
      "$PublicUrl/partner/intune/callback" `
      "$PublicUrl/partner/intune/setup-callback" `
    --enable-access-token-issuance false `
    --query "{appId:appId,id:id}" -o json | ConvertFrom-Json
  $appId = $created.appId
  $objectId = $created.id
}

az ad app update --id $appId --web-redirect-uris `
  "$PublicUrl/partner/intune/callback" `
  "$PublicUrl/partner/intune/setup-callback" | Out-Null

Write-Host "Adding Graph permissions…"
$perms = @(
  "$AppDeviceRead=Role",
  "$AppDevicePriv=Role",
  "$AppAppsRw=Role",
  "$DelAppRw=Scope",
  "$DelRoleAssign=Scope",
  "$DelOrgRead=Scope"
) -join " "

az ad app permission add --id $appId --api $Graph --api-permissions $perms 2>$null
# Azure CLI wants separate adds on some versions
foreach ($p in @(
  "$AppDeviceRead=Role", "$AppDevicePriv=Role", "$AppAppsRw=Role",
  "$DelAppRw=Scope", "$DelRoleAssign=Scope", "$DelOrgRead=Scope"
)) {
  az ad app permission add --id $appId --api $Graph --api-permissions $p 2>$null | Out-Null
}

Write-Host "Creating client secret…"
$cred = az ad app credential reset --id $appId --display-name "GlowOps Railway" --years 2 --query password -o tsv
$secret = $cred.Trim()

Write-Host "Creating service principal (if needed)…"
az ad sp create --id $appId 2>$null | Out-Null

Write-Host "Granting admin consent in YOUR tenant (customers consent when they Connect)…"
az ad app permission admin-consent --id $appId 2>$null
if ($LASTEXITCODE -ne 0) {
  Write-Warning "Admin consent failed here — open Enterprise applications → $DisplayName → Permissions → Grant admin consent."
}

Write-Host ""
Write-Host "Paste these into Railway → getglowop → Variables, then Redeploy:"
Write-Host ""
Write-Host "GLOWOPS_INTUNE_CLIENT_ID=$appId"
Write-Host "GLOWOPS_INTUNE_CLIENT_SECRET=$secret"
Write-Host ""
Write-Host "Object id: $objectId"
Write-Host "Done. Then use Deployments → Sign in with Microsoft on a customer business."
