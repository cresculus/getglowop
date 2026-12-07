"""Intune through one GlowOps app registration: browser sign-in, device read, Win32 upload.

Needs one multi-tenant Entra app registration owned by GlowOps:
  GLOWOPS_INTUNE_CLIENT_ID / GLOWOPS_INTUNE_CLIENT_SECRET
  Application permissions (admin consent per customer via Connect):
    DeviceManagementManagedDevices.Read.All
    DeviceManagementManagedDevices.PrivilegedOperations.All
    DeviceManagementApps.ReadWrite.All
  Delegated permissions (Create app registration via browser sign-in):
    Application.ReadWrite.All
    AppRoleAssignment.ReadWrite.All
    Organization.Read.All
  Redirect URIs:
    <public url>/partner/intune/callback
    <public url>/partner/intune/setup-callback

Per-business Create: customer admin signs in with Microsoft in the browser; GlowOps
creates the tenant app registration and stores the client id/secret. No PowerShell.
Connect: admin consent for the multi-tenant GlowOps app on that directory.
No customer user tokens are stored long-term. Graph calls use app-only tokens.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from deploy_kits import INSTALL_COMMAND, UNINSTALL_COMMAND, DETECT_PS1, IntuneWin

GRAPH = "https://graph.microsoft.com/beta"
GRAPH_V1 = "https://graph.microsoft.com/v1.0"
LOGIN = "https://login.microsoftonline.com"
MANAGED_SELECT = (
    "id,deviceName,manufacturer,model,serialNumber,operatingSystem,osVersion,"
    "complianceState,enrolledDateTime,lastSyncDateTime,userPrincipalName,azureADDeviceId"
)
MAX_MANAGED_DEVICES = 500
STATE_TTL_SECONDS = 15 * 60
BLOCK_SIZE = 6 * 1024 * 1024


class IntuneError(RuntimeError):
    pass


def _client() -> tuple[str, str]:
    return (
        (os.environ.get("GLOWOPS_INTUNE_CLIENT_ID") or "").strip(),
        (os.environ.get("GLOWOPS_INTUNE_CLIENT_SECRET") or "").strip(),
    )


def configured() -> bool:
    cid, secret = _client()
    return bool(cid and secret)


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _unb64url(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def sign_state(partner_id: str, business_id: str) -> str:
    _, secret = _client()
    body = _b64url(
        json.dumps({"p": partner_id, "b": business_id, "exp": int(time.time()) + STATE_TTL_SECONDS}).encode()
    )
    sig = _b64url(hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest())
    return f"{body}.{sig}"


def verify_state(state: str) -> dict[str, Any] | None:
    _, secret = _client()
    if not secret or "." not in (state or ""):
        return None
    body, sig = state.rsplit(".", 1)
    want = _b64url(hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(want, sig):
        return None
    try:
        data = json.loads(_unb64url(body))
    except (ValueError, json.JSONDecodeError):
        return None
    if int(data.get("exp") or 0) < time.time():
        return None
    return data


def consent_url(state: str, redirect_uri: str) -> str:
    cid, _ = _client()
    q = urllib.parse.urlencode(
        {
            "client_id": cid,
            "scope": "https://graph.microsoft.com/.default",
            "redirect_uri": redirect_uri,
            "state": state,
        }
    )
    return f"{LOGIN}/organizations/v2.0/adminconsent?{q}"


# --- connection rows (connections_intune). Native SQL: the column is tenant_id. ---

def _native(conn):
    fn = getattr(conn, "execute_native", None)
    if fn is None:
        raise IntuneError("Intune connections need the Supabase database.")
    return fn


def get_connection(conn, business_id: str) -> dict[str, Any] | None:
    row = _native(conn)(
        "SELECT tenant_id, status, consent_at FROM connections_intune WHERE business_id = %s",
        (business_id,),
    ).fetchone()
    if not row or row.get("status") != "connected" or not row.get("tenant_id"):
        return None
    return {"directoryId": row["tenant_id"], "connectedAt": str(row.get("consent_at") or "")}


def credentials_ready(conn) -> bool:
    try:
        row = _native(conn)(
            "select to_regclass('public.intune_app_credentials') is not null as creds"
        ).fetchone()
        return bool(row and row["creds"])
    except Exception:
        return False


def business_app(conn, business_id: str) -> dict[str, str] | None:
    """Per-business app id and secret. None when this business has not created one."""
    if not credentials_ready(conn):
        return None
    row = _native(conn)(
        "select client_id, client_secret from public.intune_app_credentials where business_id = %s",
        (business_id,),
    ).fetchone()
    if not row or not row.get("client_id") or not row.get("client_secret"):
        return None
    return {"clientId": row["client_id"], "clientSecret": row["client_secret"]}


def save_business_app(conn, business_id: str, client_id: str, client_secret: str) -> None:
    _native(conn)(
        """
        insert into public.intune_app_credentials (business_id, client_id, client_secret)
        values (%s, %s, %s)
        on conflict (business_id) do update
          set client_id = excluded.client_id, client_secret = excluded.client_secret, created_at = now()
        """,
        (business_id, client_id, client_secret),
    )


def token_for_business(conn, business_id: str, directory_id: str) -> str:
    owned = business_app(conn, business_id)
    if owned:
        return app_token(directory_id, client_id=owned["clientId"], client_secret=owned["clientSecret"])
    return app_token(directory_id)


def mint_setup_token(conn, business_id: str, partner_id: str) -> str:
    if not credentials_ready(conn):
        raise IntuneError("Apply migration 06 so this business can store its app registration.")
    raw = secrets.token_urlsafe(32)
    digest = hashlib.sha256(raw.encode()).hexdigest()
    _native(conn)(
        """
        insert into public.intune_setup_tokens (token_hash, business_id, partner_id, expires_at)
        values (%s, %s, %s, now() + interval '15 minutes')
        """,
        (digest, business_id, partner_id),
    )
    return raw


def consume_setup_token(conn, raw: str) -> dict[str, Any] | None:
    if not raw or not credentials_ready(conn):
        return None
    digest = hashlib.sha256(raw.encode()).hexdigest()
    return _native(conn)(
        """
        update public.intune_setup_tokens
        set used_at = now()
        where token_hash = %s and used_at is null and expires_at > now()
        returning business_id, partner_id
        """,
        (digest,),
    ).fetchone()


ROLE_NOTE = (
    "Sign in as Global Administrator or Privileged Role Administrator on the customer tenant. "
    "Privileged Role Administrator is the least privileged role that can approve Microsoft Graph application permissions. "
    "Application Administrator and Cloud Application Administrator can create the registration and cannot approve these permissions."
)

# Application roles on Microsoft Graph (same ids as scripts/bootstrap-glowops-intune-app.ps1)
DEVICE_READ_APP_ROLE = "2f51be20-0bb4-4fed-bf7b-db946066c75e"
DEVICE_PRIV_APP_ROLE = "5b07b0dd-2377-4e44-a38d-703f09a0dc3c"
DEVICE_APPS_RW_APP_ROLE = "78145de6-330d-4800-a6ce-494ff2d33d07"
TENANT_APP_ROLE_IDS = (DEVICE_READ_APP_ROLE, DEVICE_PRIV_APP_ROLE, DEVICE_APPS_RW_APP_ROLE)
GRAPH_APP_ID = "00000003-0000-0000-c000-000000000000"
SETUP_DELEGATED_SCOPES = (
    "openid offline_access "
    "Application.ReadWrite.All AppRoleAssignment.ReadWrite.All Organization.Read.All"
)


def setup_auth_url(state: str, redirect_uri: str) -> str:
    """Browser Microsoft sign-in so the admin can create the tenant app registration."""
    cid, _ = _client()
    if not cid:
        raise IntuneError("Intune create is not set up on this host yet (missing GLOWOPS_INTUNE_CLIENT_ID).")
    q = urllib.parse.urlencode(
        {
            "client_id": cid,
            "response_type": "code",
            "redirect_uri": redirect_uri,
            "response_mode": "query",
            "scope": SETUP_DELEGATED_SCOPES,
            "state": state,
            "prompt": "select_account",
        }
    )
    return f"{LOGIN}/organizations/oauth2/v2.0/authorize?{q}"


def exchange_setup_code(code: str, redirect_uri: str, tenant_hint: str = "organizations") -> dict[str, Any]:
    """Swap the auth code for a delegated Graph token (signed-in admin)."""
    cid, secret = _client()
    if not cid or not secret:
        raise IntuneError("Intune create is not set up on this host yet.")
    tenant = (tenant_hint or "organizations").strip() or "organizations"
    form = urllib.parse.urlencode(
        {
            "client_id": cid,
            "client_secret": secret,
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect_uri,
            "scope": SETUP_DELEGATED_SCOPES,
        }
    ).encode()
    data = _request(
        "POST",
        f"{LOGIN}/{urllib.parse.quote(tenant)}/oauth2/v2.0/token",
        raw=form,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    token = data.get("access_token")
    if not token:
        raise IntuneError("Microsoft did not return an access token after sign-in.")
    return data


def _odata_filter(expression: str) -> str:
    """Encode an OData $filter value for use in a Graph request URL."""
    return urllib.parse.quote(expression, safe="")


def _permission_denied(exc: BaseException) -> bool:
    text = str(exc)
    return any(code in text for code in (" (401)", " (403)", "Authorization_RequestDenied", "insufficient"))


def provision_tenant_app(user_token: str, business_name: str) -> dict[str, str]:
    """Create (or reuse) GlowOps app in the signed-in admin's tenant; return ids + secret."""
    name = " ".join(str(business_name or "business").split())[:60]
    display = f"GlowOps {name}".strip()
    org = _request("GET", f"{GRAPH_V1}/organization?$select=id", token=user_token)
    orgs = org.get("value") if isinstance(org, dict) else None
    if not orgs:
        raise IntuneError("Could not read the Microsoft tenant for the signed-in admin.")
    tenant_id = str(orgs[0].get("id") or "").strip()
    if not tenant_id:
        raise IntuneError("Microsoft did not return a tenant id.")

    filt = _odata_filter(f"displayName eq '{display.replace(chr(39), '')}'")
    existing = _request("GET", f"{GRAPH_V1}/applications?$filter={filt}", token=user_token)
    apps = existing.get("value") if isinstance(existing, dict) else None
    if apps:
        app = apps[0]
    else:
        app = _request(
            "POST",
            f"{GRAPH_V1}/applications",
            token=user_token,
            body={
                "displayName": display,
                "signInAudience": "AzureADMyOrg",
                "requiredResourceAccess": [
                    {
                        "resourceAppId": GRAPH_APP_ID,
                        "resourceAccess": [
                            {"id": role_id, "type": "Role"} for role_id in TENANT_APP_ROLE_IDS
                        ],
                    }
                ],
            },
        )
    app_id = str(app.get("appId") or "").strip()
    app_object_id = str(app.get("id") or "").strip()
    if not app_id or not app_object_id:
        raise IntuneError("Microsoft did not return an application id.")

    try:
        sp_filt = _odata_filter(f"appId eq '{app_id}'")
        sp_list = _request(
            "GET",
            f"{GRAPH_V1}/servicePrincipals?$filter={sp_filt}",
            token=user_token,
        )
        sps = sp_list.get("value") if isinstance(sp_list, dict) else None
        if sps:
            sp_id = str(sps[0].get("id") or "").strip()
        else:
            sp = _request("POST", f"{GRAPH_V1}/servicePrincipals", token=user_token, body={"appId": app_id})
            sp_id = str(sp.get("id") or "").strip()
        if not sp_id:
            raise IntuneError("Could not create the service principal.")
        graph_filt = _odata_filter(f"appId eq '{GRAPH_APP_ID}'")
        graph_sp = _request(
            "GET",
            f"{GRAPH_V1}/servicePrincipals?$filter={graph_filt}",
            token=user_token,
        )
        graph_rows = graph_sp.get("value") if isinstance(graph_sp, dict) else None
        if not graph_rows:
            raise IntuneError("Could not find the Microsoft Graph service principal.")
        graph_id = str(graph_rows[0].get("id") or "").strip()
        if not graph_id:
            raise IntuneError("Could not find the Microsoft Graph service principal id.")
        for role_id in TENANT_APP_ROLE_IDS:
            try:
                _request(
                    "POST",
                    f"{GRAPH_V1}/servicePrincipals/{sp_id}/appRoleAssignments",
                    token=user_token,
                    body={
                        "principalId": sp_id,
                        "resourceId": graph_id,
                        "appRoleId": role_id,
                    },
                )
            except IntuneError as exc:
                # Already assigned is fine.
                if " (400)" in str(exc) or " (409)" in str(exc):
                    continue
                if _permission_denied(exc):
                    raise IntuneError(
                        "This account cannot approve Intune application permissions. "
                        "Sign in as a Global Administrator or Privileged Role Administrator. "
                        + str(exc)
                    ) from exc
                raise
    except IntuneError:
        raise
    except Exception as exc:
        if _permission_denied(exc):
            raise IntuneError(
                "This account cannot approve Intune application permissions. "
                "Sign in as a Global Administrator or Privileged Role Administrator. "
                + str(exc)
            ) from exc
        raise IntuneError(f"Could not finish Intune app setup: {exc}") from exc

    pwd = _request(
        "POST",
        f"{GRAPH_V1}/applications/{app_object_id}/addPassword",
        token=user_token,
        body={"passwordCredential": {"displayName": "GlowOps"}},
    )
    secret = str(pwd.get("secretText") or "")
    if len(secret) < 20:
        raise IntuneError("Microsoft did not return a client secret for the new app.")
    return {"tenantId": tenant_id, "clientId": app_id, "clientSecret": secret}


def save_connection(conn, business_id: str, directory_id: str, scopes: str = "DeviceManagementApps.ReadWrite.All") -> None:
    _native(conn)(
        """
        INSERT INTO connections_intune (business_id, tenant_id, status, consent_at, scopes, updated_at)
        VALUES (%s, %s, 'connected', now(), %s, now())
        ON CONFLICT (business_id) DO UPDATE
          SET tenant_id = EXCLUDED.tenant_id, status = 'connected',
              consent_at = now(), scopes = EXCLUDED.scopes, updated_at = now()
        """,
        (business_id, directory_id, scopes),
    )


def clear_connection(conn, business_id: str) -> None:
    _native(conn)(
        "UPDATE connections_intune SET status = 'disconnected', updated_at = now() WHERE business_id = %s",
        (business_id,),
    )


# --- HTTP ---

def _request(method: str, url: str, *, token: str | None = None, body: Any = None,
             raw: bytes | None = None, headers: dict | None = None, timeout: int = 60) -> Any:
    h = dict(headers or {})
    data = raw
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        h["Content-Type"] = "application/json"
    if token:
        h["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            text = resp.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:400]
        raise IntuneError(f"{method} {url.split('?')[0]} failed ({exc.code}): {detail}") from None
    if not text:
        return {}
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {}


def app_token(directory_id: str, *, client_id: str | None = None, client_secret: str | None = None) -> str:
    env_id, env_secret = _client()
    cid = (client_id or env_id).strip()
    secret = client_secret if client_secret is not None else env_secret
    form = urllib.parse.urlencode(
        {
            "client_id": cid,
            "client_secret": secret,
            "grant_type": "client_credentials",
            "scope": "https://graph.microsoft.com/.default",
        }
    ).encode()
    data = _request(
        "POST",
        f"{LOGIN}/{urllib.parse.quote(directory_id)}/oauth2/v2.0/token",
        raw=form,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    token = data.get("access_token")
    if not token:
        raise IntuneError("Entra did not return a token. Re-run Connect Intune.")
    return token


def list_managed_devices(directory_id: str, token: str | None = None) -> tuple[list[dict[str, Any]], bool]:
    """Page managedDevices for one tenant. Returns (rows, truncated)."""
    token = token or app_token(directory_id)
    url = (
        f"{GRAPH_V1}/deviceManagement/managedDevices"
        f"?$top=50&$select={MANAGED_SELECT}"
    )
    rows: list[dict[str, Any]] = []
    truncated = False
    while url and len(rows) < MAX_MANAGED_DEVICES:
        try:
            data = _request("GET", url, token=token)
        except IntuneError as exc:
            text = str(exc)
            if " (403)" in text or " (401)" in text:
                raise IntuneError(
                    "This tenant has not granted device read. On the GlowOps app registration add "
                    "DeviceManagementManagedDevices.Read.All, then Connect again."
                ) from exc
            raise
        batch = data.get("value") or []
        if not isinstance(batch, list):
            break
        rows.extend(item for item in batch if isinstance(item, dict))
        url = data.get("@odata.nextLink") or ""
        if len(rows) >= MAX_MANAGED_DEVICES and url:
            truncated = True
            break
    return rows[:MAX_MANAGED_DEVICES], truncated


def _page_report(token: str, path: str) -> tuple[list[dict[str, Any]], bool]:
    """Page one deviceManagement report. A missing report is an empty list, not a failure."""
    url = f"{GRAPH}/{path}?$top=50"
    rows: list[dict[str, Any]] = []
    truncated = False
    while url and len(rows) < MAX_MANAGED_DEVICES:
        try:
            data = _request("GET", url, token=token)
        except IntuneError as exc:
            text = str(exc)
            if " (404)" in text or " (400)" in text:
                return rows, truncated
            if " (403)" in text or " (401)" in text:
                raise IntuneError(
                    "This tenant has not granted analytics read. On the GlowOps app registration add "
                    "DeviceManagementManagedDevices.Read.All, then Connect again. "
                    "Battery health, resource performance, anomalies, the device timeline, and device query "
                    "also need Advanced Analytics on the tenant."
                ) from exc
            raise
        batch = data.get("value") or []
        if not isinstance(batch, list):
            break
        rows.extend(item for item in batch if isinstance(item, dict))
        url = data.get("@odata.nextLink") or ""
        if len(rows) >= MAX_MANAGED_DEVICES and url:
            truncated = True
            break
    return rows[:MAX_MANAGED_DEVICES], truncated


def list_analytics(directory_id: str, token: str | None = None) -> dict[str, Any]:
    """Battery health and resource performance from Advanced Analytics."""
    token = token or app_token(directory_id)
    battery, battery_cut = _page_report(
        token, "deviceManagement/userExperienceAnalyticsBatteryHealthDevicePerformance"
    )
    resource, resource_cut = _page_report(
        token, "deviceManagement/userExperienceAnalyticsResourcePerformance"
    )
    return {
        "battery": battery,
        "resource": resource,
        "truncated": battery_cut or resource_cut,
    }


def _wait_file(token: str, file_url: str, want: str, timeout: int = 120) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        f = _request("GET", file_url, token=token)
        state = f.get("uploadState") or ""
        if state == want:
            return f
        if state.endswith("Failed") or state.endswith("TimedOut"):
            raise IntuneError(f"Intune upload stopped at {state}.")
        time.sleep(3)
    raise IntuneError(f"Intune did not reach {want} in {timeout}s.")


def _find_app(token: str, display_name: str) -> str | None:
    q = urllib.parse.quote(f"displayName eq '{display_name.replace(chr(39), chr(39) * 2)}'")
    data = _request("GET", f"{GRAPH}/deviceAppManagement/mobileApps?$filter={q}", token=token)
    for app in data.get("value") or []:
        if app.get("@odata.type") == "#microsoft.graph.win32LobApp":
            return app.get("id")
    return None


def _app_body(display_name: str, description: str) -> dict:
    return {
        "@odata.type": "#microsoft.graph.win32LobApp",
        "displayName": display_name,
        "description": description,
        "publisher": "GlowOps",
        "fileName": "GlowOpsAgent.intunewin",
        "setupFilePath": "Install.ps1",
        "installCommandLine": INSTALL_COMMAND,
        "uninstallCommandLine": UNINSTALL_COMMAND,
        "applicableArchitectures": "x64,x86",
        "minimumSupportedOperatingSystem": {"v10_1607": True},
        "installExperience": {"runAsAccount": "system", "deviceRestartBehavior": "suppress"},
        "rules": [
            {
                "@odata.type": "#microsoft.graph.win32LobAppPowerShellScriptRule",
                "ruleType": "detection",
                "enforceSignatureCheck": False,
                "runAs32Bit": False,
                "scriptContent": base64.b64encode(DETECT_PS1.encode("utf-8")).decode("ascii"),
                "operationType": "notConfigured",
                "operator": "notConfigured",
            }
        ],
        "returnCodes": [
            {"returnCode": 0, "type": "success"},
            {"returnCode": 1707, "type": "success"},
            {"returnCode": 3010, "type": "softReboot"},
            {"returnCode": 1641, "type": "hardReboot"},
            {"returnCode": 1618, "type": "retry"},
        ],
    }


def deploy_win32(
    directory_id: str,
    *,
    business_name: str,
    win: IntuneWin,
    expires: str,
    assign: str = "all",
    group_id: str = "",
    token: str | None = None,
) -> dict[str, Any]:
    """Create or refresh the GlowOps Win32 app in the customer's Intune.

    Re-deploying keeps the same app and swaps its content, so devices that already
    passed detection are left alone and new devices get the fresh join key.
    Default assign is all devices (required) — partners should not need a manual upload.
    """
    token = token or app_token(directory_id)
    display_name = f"GlowOps Agent - {business_name}"[:120]
    description = (
        f"Joins devices to {business_name} in GlowOps. Join key inside expires {expires}. "
        "Pushed from the GlowOps partner console."
    )
    app_id = _find_app(token, display_name)
    created = app_id is None
    if created:
        app = _request("POST", f"{GRAPH}/deviceAppManagement/mobileApps", token=token,
                       body=_app_body(display_name, description))
        app_id = app.get("id")
        if not app_id:
            raise IntuneError("Intune did not return an app id.")

    app_url = f"{GRAPH}/deviceAppManagement/mobileApps/{app_id}"
    lob = f"{app_url}/microsoft.graph.win32LobApp"
    version = _request("POST", f"{lob}/contentVersions", token=token, body={})
    vid = version.get("id")
    file_meta = _request(
        "POST",
        f"{lob}/contentVersions/{vid}/files",
        token=token,
        body={
            "@odata.type": "#microsoft.graph.mobileAppContentFile",
            "name": "IntunePackage.intunewin",
            "size": win.unencrypted_size,
            "sizeEncrypted": len(win.encrypted),
            "manifest": None,
            "isDependency": False,
        },
    )
    file_url = f"{lob}/contentVersions/{vid}/files/{file_meta.get('id')}"
    sas = _wait_file(token, file_url, "azureStorageUriRequestSuccess").get("azureStorageUri")
    if not sas:
        raise IntuneError("Intune did not return an upload URL.")

    block_ids = []
    for i in range(0, len(win.encrypted), BLOCK_SIZE):
        bid = base64.b64encode(f"{len(block_ids):04d}".encode()).decode()
        _request("PUT", f"{sas}&comp=block&blockid={urllib.parse.quote(bid)}",
                 raw=win.encrypted[i:i + BLOCK_SIZE], headers={"x-ms-blob-type": "BlockBlob"}, timeout=120)
        block_ids.append(bid)
    block_list = (
        '<?xml version="1.0" encoding="utf-8"?><BlockList>'
        + "".join(f"<Latest>{b}</Latest>" for b in block_ids)
        + "</BlockList>"
    ).encode()
    _request("PUT", f"{sas}&comp=blocklist", raw=block_list, headers={"Content-Type": "application/xml"})

    _request("POST", f"{file_url}/commit", token=token, body={"fileEncryptionInfo": win.encryption_info})
    _wait_file(token, file_url, "commitFileSuccess")
    _request("PATCH", app_url, token=token, body={
        "@odata.type": "#microsoft.graph.win32LobApp",
        "committedContentVersion": vid,
        "description": description,
    })

    assigned = None
    if assign in ("all", "group"):
        if assign == "group" and not group_id:
            raise IntuneError("Group id required to assign to a group.")
        target = (
            {"@odata.type": "#microsoft.graph.allDevicesAssignmentTarget"}
            if assign == "all"
            else {"@odata.type": "#microsoft.graph.groupAssignmentTarget", "groupId": group_id}
        )
        _request("POST", f"{app_url}/assign", token=token, body={
            "mobileAppAssignments": [
                {
                    "@odata.type": "#microsoft.graph.mobileAppAssignment",
                    "intent": "required",
                    "target": target,
                    "settings": {
                        "@odata.type": "#microsoft.graph.win32LobAppAssignmentSettings",
                        "notifications": "hideAll",
                        "deliveryOptimizationPriority": "notConfigured",
                    },
                }
            ]
        })
        assigned = "All devices" if assign == "all" else f"Group {group_id}"

    return {
        "appId": app_id,
        "created": created,
        "assigned": assigned,
        "portalUrl": f"https://intune.microsoft.com/#view/Microsoft_Intune_Apps/SettingsMenu/~/0/appId/{app_id}",
    }
