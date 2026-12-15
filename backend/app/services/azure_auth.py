import asyncio
import logging

import msal
import httpx
from app.config import settings
from app.services import azure_access

logger = logging.getLogger(__name__)

class LoginRecusado(Exception):
    """A conta existe na Microsoft mas não pode usar o Eça Ajuda (por exemplo, conta de aluno)."""

    def __init__(self, motivo: str):
        super().__init__(motivo)
        self.motivo = motivo


# Seconds per HTTP call to login.microsoftonline.com — without it a stalled connection hangs forever
MSAL_TIMEOUT = 20


def get_msal_app() -> msal.ConfidentialClientApplication:
    return msal.ConfidentialClientApplication(
        client_id=settings.azure_client_id,
        client_credential=settings.azure_client_secret,
        authority=f"https://login.microsoftonline.com/{settings.azure_tenant_id}",
        timeout=MSAL_TIMEOUT,
    )


async def get_azure_login_url(state: str) -> str:
    # MSAL is synchronous (network calls): run it in a thread so it never blocks the event loop
    return await asyncio.to_thread(_login_url, state)


def _login_url(state: str) -> str:
    app = get_msal_app()
    return app.get_authorization_request_url(
        scopes=["User.Read"],
        redirect_uri=settings.azure_redirect_uri,
        state=state,
    )


async def exchange_code_for_user(code: str) -> dict | None:
    def _exchange() -> dict:
        return get_msal_app().acquire_token_by_authorization_code(
            code=code,
            scopes=["User.Read"],
            redirect_uri=settings.azure_redirect_uri,
        )

    try:
        result = await asyncio.to_thread(_exchange)
    except Exception:
        logger.exception("Login Microsoft: sem resposta de login.microsoftonline.com")
        return None
    if "error" in result:
        # e.g. AADSTS7000222 = client secret expired, AADSTS50011 = redirect URI mismatch
        logger.error("Login Microsoft falhou: %s — %s", result.get("error"), (result.get("error_description") or "").splitlines()[0:1])
        return None

    access_token = result["access_token"]

    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.get(
            "https://graph.microsoft.com/v1.0/me?$select=displayName,mail,userPrincipalName,proxyAddresses,otherMails,department,onPremisesDistinguishedName",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if resp.status_code != 200:
            logger.error("Login Microsoft: Graph /me respondeu %s: %s", resp.status_code, resp.text[:300])
            return None
        profile = resp.json()

    email = _preferred_email(profile)
    onprem_dn = profile.get("onPremisesDistinguishedName")
    department = profile.get("department")
    if not azure_access.is_allowed_directory_user(onprem_dn, department):
        logger.warning("Login Microsoft recusado para %s: conta de aluno (%s)", email, onprem_dn or department)
        raise LoginRecusado("aluno")

    role = azure_access.role_from_directory_user(onprem_dn, department)
    is_admin = await _check_admin_group(access_token) or azure_access.is_email_admin(email) or role.value == "admin"

    return {
        "username": (profile.get("userPrincipalName") or "").split("@")[0],
        "email": email,
        "display_name": profile.get("displayName", ""),
        "department": department,
        "is_admin": is_admin,
        "role": role,
        "onprem_dn": onprem_dn,
        "onprem_path": azure_access.dn_to_path(onprem_dn) or None,
        "auth_provider": "azure",
    }


async def _check_admin_group(access_token: str) -> bool:
    if not settings.azure_admin_group_id:
        return False
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"https://graph.microsoft.com/v1.0/me/memberOf/{settings.azure_admin_group_id}",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        return resp.status_code == 200


def _preferred_email(profile: dict) -> str:
    candidates: list[str] = []
    if profile.get("mail"):
        candidates.append(profile["mail"])
    proxy_addresses = profile.get("proxyAddresses") or []
    candidates.extend(addr[5:] for addr in proxy_addresses if isinstance(addr, str) and addr.startswith("SMTP:"))
    candidates.extend(addr[5:] for addr in proxy_addresses if isinstance(addr, str) and addr.startswith("smtp:"))
    candidates.extend(profile.get("otherMails") or [])
    if profile.get("userPrincipalName"):
        candidates.append(profile["userPrincipalName"])

    normalized = []
    seen = set()
    for candidate in candidates:
        email = str(candidate).strip().lower()
        if "@" not in email or email in seen:
            continue
        seen.add(email)
        normalized.append(email)
    if not normalized:
        return ""
    for email in normalized:
        if email.endswith("@queiroz.pt"):
            return email
    for email in normalized:
        if ".onmicrosoft.com" not in email:
            return email
    return normalized[0]
