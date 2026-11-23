"""Pedidos sem acesso: requests from the "Sem acesso" form (email institucional / Teams, Inovar).

Since v2.19 each request is a ticket in its own category (services/access_service.py): this module only gives the
section its categories and counter, and imports the requests that arrived as alert emails before the section existed.
"""
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_perm
from app.models.ticket import ProcessedEmail, Ticket, TicketStatus
from app.models.user import User
from app.services import access_service

router = APIRouter(prefix="/access-requests", tags=["access-requests"])
PERM = "access_requests.manage"
OPEN_STATES = [TicketStatus.OPEN, TicketStatus.ASSIGNED, TicketStatus.IN_PROGRESS, TicketStatus.WAITING_USER]


@router.get("/summary")
async def summary(db: AsyncSession = Depends(get_db), _: User = Depends(require_perm(PERM))):
    """The categories of the section and how many of its tickets are open (menu badge)."""
    cats = await access_service.ensure_categories(db)
    ids = [c.id for c in cats.values()]
    waiting = (await db.execute(select(func.count()).select_from(Ticket).where(
        Ticket.category_id.in_(ids), Ticket.status.in_([TicketStatus.OPEN, TicketStatus.ASSIGNED]), Ticket.archived_at.is_(None)))).scalar_one()
    open_ = (await db.execute(select(func.count()).select_from(Ticket).where(
        Ticket.category_id.in_(ids), Ticket.status.in_(OPEN_STATES), Ticket.archived_at.is_(None)))).scalar_one()
    return {"categories": [{"id": c.id, "name": c.name, "kind": k} for k, c in cats.items()], "waiting": waiting, "open": open_}


# ── Importing the requests that arrived before this section existed ────────────────────────────────────────────
# They only exist as the alert emails ("[Helpdesk] Sem acesso ao mail institucional — …", template
# no_access_contact.html): read back from the mailbox they were sent to, through Microsoft Graph.
import html as _html
import re as _re

_ALERT_SUBJECT = "Sem acesso ao mail institucional"
_LABELS = {"Perfil": "profile", "Nome": "name", "N.º do cartão": "student_number", "Ano / turma": "year_class",
           "Email": "email", "Telefone": "phone", "Grupo de recrutamento": "recruitment_group", "Escola": "school"}
_PROFILE_KEYS = {"aluno": "aluno", "docente": "docente", "não docente": "nao_docente", "nao docente": "nao_docente"}


def _text(fragment: str) -> str:
    t = _re.sub(r"(?is)<br\s*/?>", "\n", fragment)
    t = _re.sub(r"(?s)<[^>]+>", "", t)
    return _html.unescape(t).replace("\xa0", " ").strip()


def parse_alert_email(body_html: str) -> dict | None:
    """The fields of an alert email, or None if it is not one."""
    fields: dict[str, str] = {}
    for label, value in _re.findall(r"(?is)<td[^>]*>\s*(?:<[^>]+>\s*)*([^<]{2,40}?)\s*(?:</[^>]+>\s*)*</td>\s*<td[^>]*>(.*?)</td>", body_html):
        key = _LABELS.get(_text(label))
        if key:
            fields[key] = _text(value)
    m = _re.search(r"(?is)Mensagem\s*</div>\s*<div[^>]*>(.*?)</div>", body_html)
    if not fields.get("name") or not m:
        return None
    email = fields.get("email", "")
    email = "" if not _re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) else email.lower()
    phone = "" if fields.get("phone", "—").strip() in ("—", "-") else fields["phone"]
    year, class_name = "", ""
    if fields.get("year_class"):
        parts = fields["year_class"].split()
        year, class_name = (" ".join(parts[:-1]), parts[-1]) if len(parts) > 1 else (parts[0], "")
    clean = lambda v: "" if (v or "").strip() in ("—", "-") else (v or "").strip()  # noqa: E731
    return {
        "profile": _PROFILE_KEYS.get(fields.get("profile", "").lower(), "docente"), "name": fields["name"], "email": email,
        "phone": phone, "student_number": clean(fields.get("student_number")).lower(), "year": year, "class_name": class_name.upper(),
        "school": clean(fields.get("school")), "recruitment_group": clean(fields.get("recruitment_group")), "message": _text(m.group(1)),
    }


class ImportIn(BaseModel):
    days: int = Field(90, ge=1, le=365)


# Outlook marks an email it was answered from: PidTagLastVerbExecuted 102 reply, 103 reply all, 104 forward
_LAST_VERB = "Integer 0x1081"


def _graph_time(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None


async def _answered_by_email(client, box: str, headers: dict, raw: dict, email: str, after: datetime | None) -> datetime | None:
    """When the request was already answered outside the helpdesk: the alert email was replied to or forwarded in
    Outlook, or an email went to the person from this mailbox after it arrived. None if not answered."""
    for prop in raw.get("singleValueExtendedProperties") or []:
        if prop.get("id", "").lower().endswith("0x1081") and str(prop.get("value")) in {"102", "103", "104"}:
            return _graph_time(raw.get("lastModifiedDateTime")) or after or datetime.utcnow()
    if not email:
        return None
    try:
        resp = await client.get(f"https://graph.microsoft.com/v1.0/users/{box}/mailFolders/sentitems/messages",
                                params={"$search": f'"to:{email}"', "$top": "25", "$select": "sentDateTime,toRecipients"}, headers=headers)
    except Exception:
        return None
    if resp.status_code != 200:
        return None
    for m in resp.json().get("value") or []:
        sent = _graph_time(m.get("sentDateTime"))
        to = {((r.get("emailAddress") or {}).get("address") or "").lower() for r in m.get("toRecipients") or []}
        if sent and (after is None or sent >= after) and email.lower() in to:
            return sent
    return None


async def _close_answered(db: AsyncSession, ticket: Ticket, when: datetime) -> bool:
    """A request answered by email before it was imported: closed, with a note saying so (only if nobody has
    worked on it in the helpdesk since)."""
    from app.models.ticket import Comment, TicketEvent
    from sqlalchemy.orm import selectinload
    t = (await db.execute(select(Ticket).where(Ticket.id == ticket.id).options(selectinload(Ticket.comments)))).scalar_one()
    staff_replies = [c for c in t.comments if c.deleted_at is None and c.author_id != t.creator_id]
    if t.status not in OPEN_STATES or staff_replies:
        return False
    local = when.replace(tzinfo=None)
    db.add(Comment(ticket_id=t.id, author_id=t.creator_id, is_internal=True,
                   body=f"Este pedido já tinha sido respondido por email ({local:%d/%m/%Y}), antes de ser importado para o helpdesk."))
    db.add(TicketEvent(ticket_id=t.id, actor_id=None, event_type="status_changed", message="Fechado: já respondido por email antes da importação"))
    t.status = TicketStatus.CLOSED
    await db.commit()
    return True


@router.post("/import-previous")
async def import_previous(data: ImportIn, db: AsyncSession = Depends(get_db), _: User = Depends(require_perm(PERM))):
    """Requests that arrived as alert emails before the section existed → tickets. Re-running it also tidies up:
    requests already answered by email are closed, and repeated requests from the same person are joined."""
    import asyncio
    import httpx
    from app.api.v1.settings import _read_settings
    from app.config import settings as cfg
    from app.services.email_ingest import _get_graph_token
    if (cfg.mail_reply_provider or "").strip().lower() != "graph" or not cfg.azure_client_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Só é possível importar com a leitura de emails pelo Microsoft Graph.")
    mailboxes = list(dict.fromkeys(m.strip().lower() for m in [
        _read_settings().get("no_access_contact_email") or "", cfg.graph_mail_user or "", cfg.mail_from or ""] if m and "@" in m))
    token = await asyncio.to_thread(_get_graph_token)
    if not token:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Não foi possível ligar ao Microsoft 365.")
    since = datetime.utcnow() - timedelta(days=data.days)
    imported = dict((await db.execute(select(ProcessedEmail.message_id, ProcessedEmail.ticket_id))).all())
    counts = {"added": 0, "joined": 0, "answered_closed": 0, "answered_skipped": 0, "merged": 0}
    read_ok, errors = 0, []
    seen: set[str] = set()   # the same alert can be in several of the mailboxes
    headers = {"Authorization": f"Bearer {token}", "Prefer": 'outlook.body-content-type="html"'}
    async with httpx.AsyncClient(timeout=30) as client:
        for box in mailboxes:
            url = f"https://graph.microsoft.com/v1.0/users/{box}/messages"
            params = {"$search": f'"subject:{_ALERT_SUBJECT}"', "$top": "100",
                      "$select": "subject,body,receivedDateTime,internetMessageId,lastModifiedDateTime",
                      "$expand": f"singleValueExtendedProperties($filter=id eq '{_LAST_VERB}')"}
            try:
                resp = await client.get(url, params=params, headers=headers)
                if resp.status_code == 400:   # some tenants refuse $expand with $search: without the Outlook mark
                    params.pop("$expand")
                    resp = await client.get(url, params=params, headers=headers)
            except Exception:
                errors.append(box)
                continue
            if resp.status_code != 200:
                errors.append(box)
                continue
            read_ok += 1
            # Oldest first: the first request of a person opens the ticket, the later ones join it
            raws = sorted(resp.json().get("value") or [], key=lambda r: r.get("receivedDateTime") or "")
            for raw in raws:
                mid = (raw.get("internetMessageId") or "").strip()
                subject = raw.get("subject") or ""
                received = _graph_time(raw.get("receivedDateTime"))
                # Alerts sent since v2.19 already belong to a ticket ("[Ticket #N]")
                if not mid or mid in seen or (received and received < since) or _ALERT_SUBJECT not in subject or "[Ticket #" in subject:
                    continue
                seen.add(mid)
                fields = parse_alert_email(((raw.get("body") or {}).get("content")) or "")
                if not fields:
                    continue
                answered = await _answered_by_email(client, box, headers, raw, fields.get("email", ""), received)
                if mid in imported:
                    # Imported before: close it if it had in fact been answered by email
                    t = await db.get(Ticket, imported[mid])
                    if t and answered and await _close_answered(db, t, answered):
                        counts["answered_closed"] += 1
                    continue
                if answered:
                    counts["answered_skipped"] += 1
                    continue
                existing = await access_service.same_person_ticket(db, "mail", fields, received)
                if existing:
                    ticket = await access_service.add_repeat(db, existing, fields, received)
                    counts["joined"] += 1
                else:
                    ticket = await access_service.create_ticket(db, fields, "mail", created_at=received)
                    counts["added"] += 1
                db.add(ProcessedEmail(message_id=mid, ticket_id=ticket.id, sender_email=fields.get("email") or ""))
                await db.commit()
                imported[mid] = ticket.id
    if not read_ok:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Não foi possível ler a caixa de email ({', '.join(errors) or 'sem caixa configurada'}).")
    counts["merged"] = await access_service.merge_repeated(db)
    return {**counts, "mailboxes": mailboxes}


@router.post("/tidy")
async def tidy(db: AsyncSession = Depends(get_db), _: User = Depends(require_perm(PERM))):
    """Join the repeated requests of the same person (without reading any mailbox)."""
    return {"merged": await access_service.merge_repeated(db)}
