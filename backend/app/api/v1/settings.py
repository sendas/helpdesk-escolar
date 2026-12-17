import copy
import re
import json
import logging
import os
import threading
import uuid
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel
from app.api.deps import require_admin, require_perm
from app.models.user import User
from app.config import settings as app_config
from app.services.jsonfile import write_json_atomic

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/settings", tags=["settings"])

DATA_DIR = "/app/data"
SETTINGS_FILE = os.path.join(DATA_DIR, "app_settings.json")
LOGO_DIR = os.path.join(DATA_DIR, "uploads", "branding")
MAX_LOGO_BYTES = 2 * 1024 * 1024
ALLOWED_LOGO_TYPES = {"image/png", "image/jpeg", "image/svg+xml", "image/webp"}

DEFAULT_SETTINGS = {
    "org_name": "Agrupamento de Escolas Eça de Queirós",
    "logo_url": "/marca/agrupamento.svg",  # logótipo do agrupamento (três ondas), vem com a app
    "favicon_url": "",
    "support_provider_name": "Empresa de apoio informático",
    "support_provider_email": "",
    "azure_allowed_onprem_ous": [],
    "knowledge_enabled": True,
    "suggestion_emails": [],
    "category_warnings_enabled": True,
    "login_notice_enabled": False,
    "login_notice_text": (
        "Esta plataforma é para uso exclusivo de docentes e não docentes do "
        "Agrupamento de Escolas Eça de Queirós. Caso não consiga fazer login ou "
        "não tenha acesso ao seu mail institucional, envie um mail (usando o seu "
        "mail pessoal) para helpdesk_aeeq@queiroz.pt. Obrigado."
    ),
    "no_access_contact_email": "helpdesk_aeeq@queiroz.pt",
    "ui_design": "modern",
    # Dark mode look for everyone: "grey" (dark grey/blue) or "black" (true black, for OLED screens)
    "dark_style": "grey",
    # Ready-made replies on the ticket page (editable in Configurações → Respostas-modelo)
    "quick_replies": [
        {"label": "Pedido recebido", "body": "O pedido foi recebido e está em análise. Daremos feedback assim que possível.", "status": ""},
        {"label": "Preciso de mais dados", "body": "Para conseguirmos avançar, pode indicar mais detalhes sobre o problema e, se possível, anexar uma captura de ecrã?", "status": "waiting_user"},
        {"label": "Resolvido ✓", "body": "A situação foi resolvida. Se o problema voltar a ocorrer, responda a este ticket com mais informação.", "status": "closed"},
    ],
    # "Novidades" popup shown once to each person after login (Configurações → Novidades)
    "news_enabled": False,
    "news_id": 1,
    "news_audience": "all",  # all | users (people outside the support team)
    "news_title": "Novidades no Helpdesk",
    "news_items": [
        {"icon": "badge", "title": "O seu perfil", "text": "Clique no seu avatar, no canto superior direito, para escolher como o seu nome aparece nos pedidos."},
        {"icon": "view_agenda", "title": "Os meus tickets com novo aspeto", "text": "Cada pedido mostra o estado com uma cor; os que têm novidades aparecem a negrito."},
        {"icon": "star", "title": "Avalie o atendimento", "text": "Quando o seu pedido for resolvido, dê-nos de 1 a 5 estrelas — ajuda-nos a melhorar."},
        {"icon": "content_paste", "title": "Cole capturas de ecrã", "text": "Ao escrever um pedido ou uma resposta, pode colar uma imagem (Ctrl+V) ou tirar uma fotografia no telemóvel."},
        {"icon": "notifications", "title": "Escolha o que recebe", "text": "Em \"As minhas notificações\" decide que avisos recebe por email e no telemóvel."},
    ],

    "report_enabled": False,
    "report_recipients": [],
    "report_last_sent": "",
    "demo_mode_enabled": False,
    "demo_profiles": ["teacher"],
    "demo_content_visible": False,
    # Live support chat (balão de apoio); days are ISO weekdays (1 = segunda-feira)
    "support_chat_enabled": False,
    "support_wait_minutes": 5,
    "support_hours": {
        "1": {"enabled": True, "start": "14:00", "end": "17:00"},
        "2": {"enabled": True, "start": "10:00", "end": "13:00"},
        "3": {"enabled": True, "start": "14:00", "end": "17:00"},
        "4": {"enabled": True, "start": "10:00", "end": "13:00"},
        "5": {"enabled": True, "start": "10:00", "end": "13:00"},
        "6": {"enabled": False, "start": "10:00", "end": "13:00"},
        "7": {"enabled": False, "start": "10:00", "end": "13:00"},
    },
    # Microsoft Teams channel notifications (Workflows webhook)
    "teams_webhook_url": "",
    "teams_events": ["ticket_created", "support_waiting", "ticket_overdue", "requester_reply"],
}

# Never sent by /settings/public (the Teams address lets anyone post in the channel)
PRIVATE_KEYS = {"teams_webhook_url", "teams_overdue_notified", "role_permissions_granted", "settings_migrations", "unread_tracking_since",
                "quick_replies", "report_recipients", "report_last_sent", "suggestion_emails", "azure_allowed_onprem_ous"}

UI_DESIGNS = {"modern", "classic"}
# Public demo accounts may only be docentes: technician/admin demo access would expose real data to anyone
DEMO_PROFILES = ("teacher",)


class AzureSyncSettings(BaseModel):
    allowed_onprem_ous: list[str] = []


class FeatureSettings(BaseModel):
    knowledge_enabled: bool = True
    category_warnings_enabled: bool = True


class LoginNoticeSettings(BaseModel):
    enabled: bool = False
    text: str = ""


class NoAccessContactSettings(BaseModel):
    email: str = ""


class DesignSettings(BaseModel):
    design: str = "modern"


class DarkStyleSettings(BaseModel):
    style: str = "grey"


class DemoModeSettings(BaseModel):
    enabled: bool = False
    profiles: list[str] = ["teacher"]
    content_visible: bool | None = None


class SuggestionEmailSettings(BaseModel):
    emails: list[str] = []


@router.get("/public")
async def public_settings():
    data = {k: v for k, v in _read_settings().items() if k not in PRIVATE_KEYS}
    data["demo_profiles"] = [p for p in (data.get("demo_profiles") or []) if p in DEMO_PROFILES] or ["teacher"]
    return data


@router.put("")
async def update_settings(
    org_name: str = Form(...),
    support_provider_name: str = Form("Empresa de apoio informático"),
    support_provider_email: str = Form(""),
    logo: UploadFile | None = File(None),
    _: User = Depends(require_perm("settings.manage")),
):
    data = _read_settings()
    data["org_name"] = org_name.strip() or DEFAULT_SETTINGS["org_name"]
    data["support_provider_name"] = support_provider_name.strip() or DEFAULT_SETTINGS["support_provider_name"]
    data["support_provider_email"] = support_provider_email.strip()

    if logo and logo.filename:
        if logo.content_type not in ALLOWED_LOGO_TYPES:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Logotipo inválido. Use PNG, JPG, SVG ou WEBP.")
        content = await logo.read()
        if len(content) > MAX_LOGO_BYTES:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Logotipo demasiado grande. Máximo: 2 MB.")
        os.makedirs(LOGO_DIR, exist_ok=True)
        ext = os.path.splitext(logo.filename)[1].lower()
        stored_name = f"logo-{uuid.uuid4().hex}{ext}"
        with open(os.path.join(LOGO_DIR, stored_name), "wb") as f:
            f.write(content)
        data["logo_url"] = f"/uploads/branding/{stored_name}"

    _write_settings(data)
    return data


@router.get("/azure-sync")
async def get_azure_sync_settings(_: User = Depends(require_perm("settings.manage"))):
    allowed = _normalize_ou_list(_read_settings().get("azure_allowed_onprem_ous", []))
    return {"allowed_onprem_ous": allowed}


@router.put("/azure-sync")
async def update_azure_sync_settings(payload: AzureSyncSettings, _: User = Depends(require_perm("settings.manage"))):
    data = _read_settings()
    data["azure_allowed_onprem_ous"] = _normalize_ou_list(payload.allowed_onprem_ous)
    _write_settings(data)
    return {"allowed_onprem_ous": data["azure_allowed_onprem_ous"]}


@router.put("/features")
async def update_feature_settings(payload: FeatureSettings, _: User = Depends(require_perm("settings.manage"))):
    data = _read_settings()
    data["knowledge_enabled"] = payload.knowledge_enabled
    data["category_warnings_enabled"] = payload.category_warnings_enabled
    _write_settings(data)
    return {"knowledge_enabled": data["knowledge_enabled"], "category_warnings_enabled": data["category_warnings_enabled"]}


@router.put("/login-notice")
async def update_login_notice(payload: LoginNoticeSettings, _: User = Depends(require_perm("settings.manage"))):
    data = _read_settings()
    data["login_notice_enabled"] = payload.enabled
    text = payload.text.strip()
    if text:
        data["login_notice_text"] = text
    _write_settings(data)
    return {"login_notice_enabled": data["login_notice_enabled"], "login_notice_text": data["login_notice_text"]}


@router.put("/no-access-contact")
async def update_no_access_contact(payload: NoAccessContactSettings, _: User = Depends(require_perm("settings.manage"))):
    data = _read_settings()
    email = payload.email.strip()
    if not email or "@" not in email:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email inválido")
    data["no_access_contact_email"] = email
    _write_settings(data)
    return {"no_access_contact_email": data["no_access_contact_email"]}


@router.put("/design")
async def update_design(payload: DesignSettings, _: User = Depends(require_perm("settings.manage"))):
    if payload.design not in UI_DESIGNS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Design inválido")
    data = _read_settings()
    data["ui_design"] = payload.design
    _write_settings(data)
    return {"ui_design": data["ui_design"]}


class QuickReply(BaseModel):
    label: str
    body: str
    status: str = ""


class QuickRepliesPayload(BaseModel):
    replies: list[QuickReply]


_REPLY_STATES = {"", "open", "assigned", "in_progress", "waiting_user", "resolved", "closed"}


@router.get("/quick-replies")
async def get_quick_replies(_: User = Depends(require_perm("tickets.manage"))):
    return {"replies": _read_settings().get("quick_replies") or []}


@router.put("/quick-replies")
async def update_quick_replies(payload: QuickRepliesPayload, _: User = Depends(require_perm("settings.manage"))):
    replies = []
    for r in payload.replies[:20]:
        label, body = r.label.strip()[:40], r.body.strip()[:4000]
        if not label or not body:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cada resposta-modelo precisa de um nome e de um texto.")
        if r.status not in _REPLY_STATES:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Estado inválido numa resposta-modelo.")
        replies.append({"label": label, "body": body, "status": r.status})
    _update_settings({"quick_replies": replies})
    return {"replies": replies}


class NewsItem(BaseModel):
    icon: str = "new_releases"
    title: str
    text: str = ""


class NewsSettings(BaseModel):
    enabled: bool = False
    audience: str = "all"
    title: str = "Novidades no Helpdesk"
    items: list[NewsItem] = []
    republish: bool = False


@router.put("/news")
async def update_news(payload: NewsSettings, _: User = Depends(require_perm("settings.manage"))):
    items = []
    for it in payload.items[:10]:
        title, text = it.title.strip()[:80], it.text.strip()[:400]
        if not title:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cada novidade precisa de um título.")
        icon = it.icon.strip()[:40] if re.fullmatch(r"[a-z0-9_]{1,40}", it.icon.strip()) else "new_releases"
        items.append({"icon": icon, "title": title, "text": text})
    if payload.enabled and not items:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Acrescente pelo menos uma novidade antes de ligar o aviso.")
    changes = {
        "news_enabled": payload.enabled, "news_audience": payload.audience if payload.audience in {"all", "users"} else "all",
        "news_title": payload.title.strip()[:80] or "Novidades no Helpdesk", "news_items": items,
    }
    if payload.republish:
        changes["news_id"] = int(_read_settings().get("news_id") or 1) + 1
    data = _update_settings(changes)
    return {k: data[k] for k in ("news_enabled", "news_id", "news_audience", "news_title", "news_items")}


class ReportSettings(BaseModel):
    enabled: bool = False
    recipients: list[str] = []


@router.get("/report")
async def get_report_settings(_: User = Depends(require_perm("settings.manage"))):
    s = _read_settings()
    return {"enabled": bool(s.get("report_enabled")), "recipients": s.get("report_recipients") or [], "last_sent": s.get("report_last_sent") or ""}


@router.put("/report")
async def update_report_settings(payload: ReportSettings, _: User = Depends(require_perm("settings.manage"))):
    recipients = [e.strip().lower() for e in payload.recipients if e.strip()]
    if any("@" not in e for e in recipients):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Há um email inválido na lista.")
    data = _update_settings({"report_enabled": payload.enabled, "report_recipients": recipients[:20]})
    return {"enabled": data["report_enabled"], "recipients": data["report_recipients"], "last_sent": data.get("report_last_sent") or ""}


@router.put("/dark-style")
async def update_dark_style(payload: DarkStyleSettings, _: User = Depends(require_perm("settings.manage"))):
    if payload.style not in {"grey", "black"}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Estilo de modo escuro inválido")
    data = _update_settings({"dark_style": payload.style})
    return {"dark_style": data["dark_style"]}


@router.put("/demo-mode")
async def update_demo_mode(payload: DemoModeSettings, _: User = Depends(require_perm("settings.manage"))):
    profiles = [p for p in DEMO_PROFILES if p in payload.profiles]
    if payload.enabled and not profiles:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Escolha pelo menos um perfil para o modo demo")
    data = _read_settings()
    data["demo_mode_enabled"] = payload.enabled
    data["demo_profiles"] = profiles or ["teacher"]
    if payload.content_visible is not None:
        data["demo_content_visible"] = payload.content_visible
    _write_settings(data)
    return {
        "demo_mode_enabled": data["demo_mode_enabled"],
        "demo_profiles": data["demo_profiles"],
        "demo_content_visible": data.get("demo_content_visible", False),
    }


class SupportDay(BaseModel):
    enabled: bool = False
    start: str = "09:00"
    end: str = "17:00"


class SupportChatSettings(BaseModel):
    enabled: bool = True
    wait_minutes: int = 5
    hours: dict[str, SupportDay] = {}


@router.put("/support-chat")
async def update_support_chat(payload: SupportChatSettings, _: User = Depends(require_perm("settings.manage"))):
    import re
    hours = {}
    for day in [str(d) for d in range(1, 8)]:
        d = payload.hours.get(day) or SupportDay()
        if not (re.fullmatch(r"\d{2}:\d{2}", d.start) and re.fullmatch(r"\d{2}:\d{2}", d.end)):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Horas inválidas: use o formato HH:MM.")
        if d.enabled and d.start >= d.end:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="A hora de fim tem de ser depois da hora de início.")
        hours[day] = d.model_dump()
    data = _read_settings()
    data["support_chat_enabled"] = payload.enabled
    data["support_wait_minutes"] = max(1, min(payload.wait_minutes, 120))
    data["support_hours"] = hours
    _write_settings(data)
    return {k: data[k] for k in ("support_chat_enabled", "support_wait_minutes", "support_hours")}


class TeamsSettings(BaseModel):
    webhook_url: str = ""
    events: list[str] = []


def _teams_view(data: dict) -> dict:
    url = data.get("teams_webhook_url") or ""
    return {"configured": bool(url), "webhook_url": url, "events": data.get("teams_events") or []}


@router.get("/teams")
async def get_teams(_: User = Depends(require_perm("settings.manage"))):
    return _teams_view(_read_settings())


@router.put("/teams")
async def update_teams(payload: TeamsSettings, _: User = Depends(require_perm("settings.manage"))):
    from app.services.teams_service import EVENTS
    url = payload.webhook_url.strip()
    if url and not url.startswith("https://"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="O endereço do Teams tem de começar por https://")
    data = _read_settings()
    data["teams_webhook_url"] = url
    data["teams_events"] = [e for e in payload.events if e in EVENTS]
    _write_settings(data)
    return _teams_view(data)


@router.post("/teams/test")
async def test_teams(payload: TeamsSettings, current_user: User = Depends(require_perm("settings.manage"))):
    from app.services import teams_service
    url = payload.webhook_url.strip() or _read_settings().get("teams_webhook_url")
    card = teams_service.build_card(
        "✅ Helpdesk ligado a este canal",
        f"Mensagem de teste enviada por {teams_service._short(current_user.display_name)}. Os avisos do helpdesk vão aparecer aqui.",
        url=app_config.frontend_url, button="Abrir o helpdesk",
    )
    ok, error = await teams_service.post(card, url)
    if not ok:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error)
    return {"ok": True}


@router.get("/suggestion-emails")
async def get_suggestion_emails(_: User = Depends(require_perm("settings.manage"))):
    return {"suggestion_emails": _read_settings().get("suggestion_emails") or []}


@router.put("/suggestion-emails")
async def update_suggestion_emails(payload: SuggestionEmailSettings, _: User = Depends(require_perm("settings.manage"))):
    data = _read_settings()
    clean = [e.strip().lower() for e in payload.emails if e.strip()]
    data["suggestion_emails"] = clean
    _write_settings(data)
    return {"suggestion_emails": data["suggestion_emails"]}


def apply_settings_migrations() -> None:
    """One-off changes to saved settings when a new version changes a default."""
    data = _read_settings()
    done = set(data.get("settings_migrations") or [])
    changed = False
    if "support_chat_off_by_default" not in done:
        # The live-support bubble starts switched off; an administrator turns it on in Configurações
        data["support_chat_enabled"] = False
        done.add("support_chat_off_by_default")
        changed = True
    if not data.get("unread_tracking_since"):
        # "Não lido" only counts activity from the moment this feature was installed
        from datetime import datetime
        data["unread_tracking_since"] = datetime.utcnow().isoformat()
        changed = True
    if changed:
        data["settings_migrations"] = sorted(done)
        _write_settings(data)


_settings_cache: tuple[tuple[int, int], dict] | None = None
_settings_lock = threading.Lock()


def logotipo_novo_do_agrupamento() -> None:
    """Uma só vez (17/12/2026): o logótipo do agrupamento passa ao desenho novo das três ondas, que vem com a app
    (/marca/agrupamento.svg). O carregado antes nas Configurações era o antigo; o ícone do separador volta a ser o do
    Eça Ajuda (estava igual ao logótipo). Um logótipo carregado depois disto fica."""
    if not os.path.exists(SETTINGS_FILE):
        return
    data = _read_settings()
    if data.get("logo_agrupamento_2026"):
        return
    antigo = data.get("logo_url") or ""
    data["logo_url"] = DEFAULT_SETTINGS["logo_url"]
    if not data.get("favicon_url") or data.get("favicon_url") == antigo:
        data["favicon_url"] = ""
    data["logo_agrupamento_2026"] = True
    _write_settings(data)


def _read_settings() -> dict:
    """Current settings (a fresh copy the caller may change). The file is only parsed again when it changes."""
    global _settings_cache
    try:
        st = os.stat(SETTINGS_FILE)
    except FileNotFoundError:
        return dict(DEFAULT_SETTINGS)
    key = (st.st_mtime_ns, st.st_size)
    cached = _settings_cache
    if cached is None or cached[0] != key:
        try:
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
        except (OSError, json.JSONDecodeError):
            logger.exception("app_settings.json ilegível; a usar as configurações por omissão")
            return dict(DEFAULT_SETTINGS)
        cached = (key, saved if isinstance(saved, dict) else {})
        _settings_cache = cached
    return copy.deepcopy({**DEFAULT_SETTINGS, **cached[1]})


def _write_settings(data: dict) -> None:
    global _settings_cache
    with _settings_lock:
        write_json_atomic(SETTINGS_FILE, data)
        _settings_cache = None


def _update_settings(changes: dict) -> dict:
    """Change only some keys, on top of what is on disk right now (so a slow task never undoes an admin's change)."""
    with _settings_lock:
        data = _read_settings()
        data.update(changes)
        write_json_atomic(SETTINGS_FILE, data)
        global _settings_cache
        _settings_cache = None
    return data


def _normalize_ou_list(value) -> list[str]:
    if isinstance(value, str):
        items = value.split(",")
    elif isinstance(value, list):
        items = value
    else:
        items = []
    seen: set[str] = set()
    normalized: list[str] = []
    for item in items:
        ou = str(item).strip()
        key = ou.lower()
        if ou and key not in seen:
            normalized.append(ou)
            seen.add(key)
    return normalized
