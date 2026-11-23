"""Ratings, @mentions, quick replies, monthly report, planned maintenance and the mailbox."""
from datetime import date, timedelta

import pytest

from tests.test_notifications import outbox  # noqa: F401  (fixture)
from tests.test_smoke import _new_ticket

pytestmark = pytest.mark.asyncio(loop_scope="session")


async def test_requester_rates_a_finished_ticket(client, people, api):
    tid = await _new_ticket(client, people, api, "Avaliar")
    r = await client.put(f"{api}/tickets/{tid}/rating", headers=people["prof"]["h"], json={"stars": 5})
    assert r.status_code == 400  # not finished yet
    await client.patch(f"{api}/admin/tickets/{tid}", headers=people["tec"]["h"], json={"status": "resolved"})
    assert (await client.put(f"{api}/tickets/{tid}/rating", headers=people["tec"]["h"], json={"stars": 5})).status_code == 404
    r = await client.put(f"{api}/tickets/{tid}/rating", headers=people["prof"]["h"], json={"stars": 4, "comment": "Rápido!"})
    assert r.status_code == 200 and r.json()["stars"] == 4
    t = (await client.get(f"{api}/tickets/{tid}", headers=people["tec"]["h"])).json()
    assert t["rating"]["stars"] == 4
    stats = (await client.get(f"{api}/admin/stats", headers=people["adm"]["h"])).json()["ratings"]
    assert stats["count"] >= 1 and stats["recent_comments"][0]["comment"] == "Rápido!"


async def test_mentions_notify_only_who_may_read(client, people, api, outbox):  # noqa: F811
    tid = await _new_ticket(client, people, api, "Menções")
    outbox.clear()
    # Internal note: the docente mentioned is ignored, the technician is told
    r = await client.post(f"{api}/tickets/{tid}/comments", headers=people["tec"]["h"], json={
        "body": "@Rui @Maria vejam isto", "is_internal": True, "mention_ids": [people["tec2"]["id"], people["prof"]["id"]],
    })
    assert r.status_code == 201
    assert r.json()["mention_ids"] == str(people["tec2"]["id"])
    mentioned = [to for to, ev, _ in outbox if ev == "mentioned"]
    assert mentioned == ["tec2@escola.pt"]


async def test_quick_replies_are_editable(client, people, api):
    r = await client.get(f"{api}/settings/quick-replies", headers=people["tec"]["h"])
    assert r.status_code == 200 and len(r.json()["replies"]) == 3
    r = await client.put(f"{api}/settings/quick-replies", headers=people["adm"]["h"], json={"replies": [
        {"label": "Visita agendada", "body": "Vamos passar pela sala amanhã.", "status": "in_progress"},
    ]})
    assert r.status_code == 200
    assert (await client.get(f"{api}/settings/quick-replies", headers=people["tec"]["h"])).json()["replies"][0]["label"] == "Visita agendada"
    assert (await client.put(f"{api}/settings/quick-replies", headers=people["tec"]["h"], json={"replies": []})).status_code == 403
    public = (await client.get(f"{api}/settings/public")).json()
    assert "quick_replies" not in public and "suggestion_emails" not in public


async def test_monthly_report(client, people, api):
    from datetime import datetime
    from zoneinfo import ZoneInfo
    now = datetime.now(ZoneInfo("Europe/Lisbon"))
    month = f"{now.year:04d}-{now.month:02d}"
    r = await client.get(f"{api}/admin/report", params={"month": month}, headers=people["adm"]["h"])
    assert r.status_code == 200 and r.json()["created"] >= 1
    html = (await client.get(f"{api}/admin/report/html", params={"month": month}, headers=people["adm"]["h"])).text
    assert "Relatório de" in html and "Pedidos por escola" in html
    assert (await client.get(f"{api}/admin/report", headers=people["prof"]["h"])).status_code == 403


async def test_planned_maintenance_creates_tickets(client, people, api):
    cats = (await client.get(f"{api}/categories", headers=people["adm"]["h"])).json()
    schools = (await client.get(f"{api}/schools", headers=people["adm"]["h"])).json()
    r = await client.post(f"{api}/planning", headers=people["tec"]["h"], json={
        "title": "Verificar projetores", "description": "Todas as salas.", "category_id": cats[0]["id"], "school_id": schools[0]["id"],
        "assignee_id": people["tec2"]["id"], "frequency": "monthly", "next_run": (date.today() - timedelta(days=1)).isoformat(),
    })
    assert r.status_code == 201, r.text
    plan_id = r.json()["id"]
    from app.database import AsyncSessionLocal
    from app.services import planning_service
    async with AsyncSessionLocal() as db:
        assert await planning_service.run_due(db) == 1
    plans = (await client.get(f"{api}/planning", headers=people["tec"]["h"])).json()["items"]
    plan = next(p for p in plans if p["id"] == plan_id)
    assert plan["last_ticket_id"] and date.fromisoformat(plan["next_run"]) > date.today()
    t = (await client.get(f"{api}/tickets/{plan['last_ticket_id']}", headers=people["tec2"]["h"])).json()
    assert t["title"] == "Verificar projetores" and any(a["id"] == people["tec2"]["id"] for a in t["assignees"])
    assert (await client.post(f"{api}/planning", headers=people["prof"]["h"], json={})).status_code in (403, 422)


async def test_mailbox_with_a_fake_connection(client, people, api, monkeypatch):
    from app.services import mailbox as mb

    png = b"\x89PNG\r\n\x1a\n" + b"0" * 40

    class Fake:
        name = "graph"
        can_archive = True
        read = {}

        async def list(self, page):
            return [mb.MailSummary("m1", "Impressora encravada", "Maria", "prof@escola.pt", "2026-09-29T10:00:00Z", False,
                                   "A impressora da sala 3...", True, "<m1@x>")], False

        async def get(self, mid, with_content=False):
            return mb.MailMessage("m1", "Impressora encravada", "Maria", "prof@escola.pt", "2026-09-29T10:00:00Z", False,
                                  "A impressora...", True, "<m1@x>", body="A impressora da sala 3 está encravada.",
                                  attachments=[mb.MailAttachment("foto.png", "image/png", len(png), png if with_content else None),
                                               mb.MailAttachment("virus.exe", "application/octet-stream", 3, b"MZx" if with_content else None)])

        async def set_read(self, mid, read):
            Fake.read[mid] = read

        async def archive(self, mid):
            pass

    monkeypatch.setattr(mb, "get_provider", lambda: Fake())
    assert (await client.get(f"{api}/mailbox", headers=people["prof"]["h"])).status_code == 403
    listing = (await client.get(f"{api}/mailbox", headers=people["tec"]["h"])).json()
    assert listing["configured"] and listing["items"][0]["sender_known"] and listing["items"][0]["ticket_id"] is None
    detail = (await client.get(f"{api}/mailbox/message", params={"id": "m1"}, headers=people["tec"]["h"])).json()
    assert detail["sender"]["id"] == people["prof"]["id"] and len(detail["attachments"]) == 2
    cats = (await client.get(f"{api}/categories", headers=people["adm"]["h"])).json()
    schools = (await client.get(f"{api}/schools", headers=people["adm"]["h"])).json()
    r = await client.post(f"{api}/mailbox/ticket", headers=people["tec"]["h"], json={"id": "m1", "category_id": cats[0]["id"], "school_id": schools[0]["id"]})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["requester_found"] and out["attachments"] == 1 and out["skipped"] == ["virus.exe"]
    t = (await client.get(f"{api}/tickets/{out['ticket_id']}", headers=people["prof"]["h"])).json()
    assert t["creator"]["id"] == people["prof"]["id"] and t["title"] == "Impressora encravada"
    assert Fake.read.get("m1") is True
    listing = (await client.get(f"{api}/mailbox", headers=people["tec"]["h"])).json()
    assert listing["items"][0]["ticket_id"] == out["ticket_id"]
    # The same email cannot be imported twice
    r = await client.post(f"{api}/mailbox/attach", headers=people["tec"]["h"], json={"id": "m1", "ticket_id": out["ticket_id"]})
    assert r.status_code == 409


async def test_no_access_form_for_students(client, api, monkeypatch):
    from app.api.v1.settings import _update_settings
    from app.config import settings
    from app.services import email_service
    sent = []

    async def fake(to, data):
        sent.append(data)

    monkeypatch.setattr(settings, "mail_server", "smtp.test")
    monkeypatch.setattr(email_service, "send_no_access_contact", fake)
    _update_settings({"no_access_contact_email": "apoio@escola.pt"})
    base = {"profile": "aluno", "name": "João Aluno", "message": "Não consigo entrar", "school": "EB Eça"}
    r = await client.post(f"{api}/auth/no-access-contact", json={**base, "student_number": "12345", "year": "8.º", "class_name": "b"})
    assert r.status_code == 400 and "cartão" in r.json()["detail"]
    r = await client.post(f"{api}/auth/no-access-contact", json={**base, "student_number": "A12345", "year": "8.º", "class_name": "b"})
    assert r.status_code == 200, r.text
    assert sent[-1]["student_number"] == "a12345" and sent[-1]["class_name"] == "B" and sent[-1]["email"] == ""
    # Staff still need an email
    r = await client.post(f"{api}/auth/no-access-contact", json={"profile": "docente", "name": "X", "message": "Y"})
    assert r.status_code == 400


async def test_own_profile_name(client, people, api):
    h = people["tec2"]["h"]
    r = await client.put(f"{api}/users/me/profile", headers=h, json={"display_name": "  Rui   Silva Docente-550 - Informática ", "phone": "912345678"})
    assert r.status_code == 200, r.text
    me = r.json()
    assert me["display_name"] == "Rui Silva Docente-550 - Informática" and me["name_locked"] and me["phone"] == "912345678"
    assert (await client.put(f"{api}/users/me/profile", headers=h, json={"display_name": "R"})).status_code == 400
    me = (await client.put(f"{api}/users/me/profile", headers=h, json={"reset_name": True})).json()
    assert me["display_name"] == "Rui Técnico" and not me["name_locked"]


async def test_weekly_resolved_never_exceeds_created(client, people, api):
    weekly = (await client.get(f"{api}/admin/stats", headers=people["adm"]["h"])).json()["weekly"]
    assert all(w["resolved"] <= w["created"] for w in weekly)


async def test_news_popup(client, people, api):
    public = (await client.get(f"{api}/settings/public")).json()
    assert public["news_enabled"] is False and len(public["news_items"]) == 5
    r = await client.put(f"{api}/settings/news", headers=people["adm"]["h"], json={
        "enabled": True, "audience": "all", "title": "Novidades", "items": [{"icon": "star", "title": "Avalie", "text": "x"}], "republish": True,
    })
    assert r.status_code == 200 and r.json()["news_id"] == 2
    assert (await client.put(f"{api}/settings/news", headers=people["prof"]["h"], json={"items": []})).status_code == 403
    me = (await client.get(f"{api}/users/me", headers=people["prof"]["h"])).json()
    assert me["news_seen"] == 0
    assert (await client.put(f"{api}/users/me/news-seen", headers=people["prof"]["h"], json={"news_id": 2})).status_code == 204
    assert (await client.get(f"{api}/users/me", headers=people["prof"]["h"])).json()["news_seen"] == 2


async def test_mailbox_reply_forward_delete(client, people, api, monkeypatch):
    from app.services import mailbox as mb
    calls = []

    class Fake:
        name = "graph"
        can_archive = True

        async def reply(self, mid, text, reply_all=False):
            calls.append(("reply", mid, text, reply_all))

        async def forward(self, mid, recipients, text):
            calls.append(("forward", mid, recipients, text))

        async def delete(self, mid):
            calls.append(("delete", mid))

        async def set_read(self, mid, read):
            pass

    monkeypatch.setattr(mb, "get_provider", lambda: Fake())
    tec = people["tec"]["h"]
    assert (await client.post(f"{api}/mailbox/reply", headers=tec, json={"id": "m9", "text": "  "})).status_code == 400
    r = await client.post(f"{api}/mailbox/reply", headers=tec, json={"id": "m9", "text": "Obrigado, já tratámos.", "reply_all": True})
    assert r.status_code == 204
    assert calls[-1][0] == "reply" and calls[-1][3] is True and "Tiago Costa" in calls[-1][2]  # signed by who answered
    r = await client.post(f"{api}/mailbox/forward", headers=tec, json={"id": "m9", "to": ["prof@escola.pt", "externo@gmail.com"], "text": "Para conhecimento"})
    assert r.status_code == 204
    assert calls[-1][2] == [("prof@escola.pt", people and "Maria Serra Docente-510 - Física e Química"), ("externo@gmail.com", "")]
    assert (await client.post(f"{api}/mailbox/forward", headers=tec, json={"id": "m9", "to": ["não-é-email"]})).status_code == 400
    assert (await client.post(f"{api}/mailbox/delete", headers=tec, json={"id": "m9"})).status_code == 204
    assert calls[-1] == ("delete", "m9")
    # Only the support team sends from the helpdesk address
    assert (await client.post(f"{api}/mailbox/reply", headers=people["prof"]["h"], json={"id": "m9", "text": "x"})).status_code == 403


async def test_inactivity_never_closes_a_ticket_waiting_for_the_team(client, people, api, outbox):  # noqa: F811
    from datetime import datetime
    from sqlalchemy import text
    from app.database import AsyncSessionLocal
    from app.services import inactivity_service

    waiting_user = await _new_ticket(client, people, api, "Equipa respondeu por último")
    waiting_team = await _new_ticket(client, people, api, "Docente respondeu por último")
    for tid in (waiting_user, waiting_team):
        await client.post(f"{api}/tickets/{tid}/comments", headers=people["tec"]["h"], json={"body": "Já reiniciou o computador?"})
    await client.post(f"{api}/tickets/{waiting_team}/comments", headers=people["prof"]["h"], json={"body": "Sim, continua igual."})

    async def age(sql, days):
        async with AsyncSessionLocal() as db:
            await db.execute(text(sql), {"ids": f"{waiting_user},{waiting_team}", "t": datetime.utcnow() - timedelta(days=days)})
            await db.commit()

    async def run():
        async with AsyncSessionLocal() as db:
            await inactivity_service.run_inactivity_check(db)

    async def status(tid):
        return (await client.get(f"{api}/tickets/{tid}", headers=people["tec"]["h"])).json()["status"]

    in_ids = "instr(',' || :ids || ',', ',' || {col} || ',') > 0"
    await age("UPDATE tickets SET updated_at = :t WHERE " + in_ids.format(col="id"), 8)
    outbox.clear()
    await run()
    # Team replied last: the requester is warned. Docente replied last: the team is asked where things stand
    asked = [(to, data) for to, ev, data in outbox if ev == "status_request"]
    assert {to for to, _ in asked} >= {"tec@escola.pt"} and "prof@escola.pt" not in {to for to, _ in asked}
    assert all(d["id"] == waiting_team and d["last_message"] == "Sim, continua igual." for _, d in asked)
    assert [(to, d["id"]) for to, ev, d in outbox if ev == "status_followup"] == [("prof@escola.pt", waiting_team)]
    outbox.clear()
    await run()
    assert not [1 for _, ev, d in outbox if ev == "status_request" and d["id"] == waiting_team]  # once a week only

    await age("UPDATE ticket_events SET created_at = :t WHERE event_type = 'inactivity_warning' AND " + in_ids.format(col="ticket_id"), 3)
    await age("UPDATE tickets SET updated_at = :t WHERE " + in_ids.format(col="id"), 10)
    await run()
    assert await status(waiting_user) == "closed"
    assert await status(waiting_team) != "closed"


async def test_files_of_a_private_message_stay_private(client, people, api):
    tid = await _new_ticket(client, people, api, "Anexo privado")
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
    msg = (await client.post(f"{api}/tickets/{tid}/comments", headers=people["tec"]["h"],
                             json={"body": "Segue a fatura", "private_to_ids": [people["dir"]["id"]]})).json()
    # Only the author of the message can attach to it
    r = await client.post(f"{api}/tickets/{tid}/attachments", headers=people["tec2"]["h"],
                          files={"file": ("x.png", png, "image/png")}, data={"comment_id": str(msg["id"])})
    assert r.status_code == 404
    r = await client.post(f"{api}/tickets/{tid}/attachments", headers=people["tec"]["h"],
                          files={"file": ("fatura.png", png, "image/png")}, data={"comment_id": str(msg["id"])})
    assert r.status_code == 201 and r.json()["comment_id"] == msg["id"]
    aid = r.json()["id"]
    note = (await client.post(f"{api}/tickets/{tid}/comments", headers=people["tec"]["h"], json={"body": "Nota", "is_internal": True})).json()
    nid = (await client.post(f"{api}/tickets/{tid}/attachments", headers=people["tec"]["h"],
                             files={"file": ("nota.png", png, "image/png")}, data={"comment_id": str(note["id"])})).json()["id"]

    def files(who):
        return client.get(f"{api}/tickets/{tid}", headers=people[who]["h"])

    seen = {who: {a["id"] for a in (await files(who)).json()["attachments"]} for who in ("tec", "tec2", "prof")}
    assert seen["tec"] == {aid, nid}
    assert seen["tec2"] == {nid}          # another technician: the note's file, not the private one
    assert seen["prof"] == set()          # the requester: neither
    dl = lambda who, a: client.get(f"{api}/tickets/{tid}/attachments/{a}/download", headers=people[who]["h"])  # noqa: E731
    assert (await dl("dir", aid)).status_code == 200
    assert (await dl("tec2", aid)).status_code == 404
    assert (await dl("prof", aid)).status_code == 404
    assert (await dl("prof", nid)).status_code == 404
    events = (await files("prof")).json()["events"]
    assert not any("fatura.png" in e["message"] or "nota.png" in e["message"] for e in events)


async def test_rooms_by_school_and_duplicate_warning(client, people, api):
    cats = (await client.get(f"{api}/categories", headers=people["adm"]["h"])).json()
    schools = {s["name"]: s for s in (await client.get(f"{api}/schools", headers=people["prof"]["h"])).json()}
    eq, vg = schools["Escola Eça de Queirós"], schools["Escola Vasco da Gama"]
    eq_rooms = (await client.get(f"{api}/rooms", params={"school_id": eq["id"]}, headers=people["prof"]["h"])).json()
    vg_rooms = (await client.get(f"{api}/rooms", params={"school_id": vg["id"]}, headers=people["prof"]["h"])).json()
    assert len(eq_rooms) == 50 and len(vg_rooms) == 29
    sala12 = next(r for r in eq_rooms if r["code"] == "EQ12T")
    assert sala12["label"] == "Sala TIC 12 · EQ12T"

    def new(room_id, school_id, confirm=False, who="prof"):
        return client.post(f"{api}/tickets", headers=people[who]["h"], json={
            "title": "Computador não liga", "description": "x", "category_id": cats[0]["id"], "school_id": school_id,
            "room_id": room_id, "confirm_duplicate": confirm})

    assert (await new(vg_rooms[0]["id"], eq["id"])).status_code == 400   # a room of another school
    first = await new(sala12["id"], eq["id"])
    assert first.status_code == 201 and first.json()["room"]["code"] == "EQ12T"
    # Someone else, same room, same week: shown the ticket and asked to confirm
    recent = (await client.get(f"{api}/rooms/{sala12['id']}/recent", headers=people["tec2"]["h"])).json()
    assert [t["id"] for t in recent["tickets"]] == [first.json()["id"]]
    dup = await new(sala12["id"], eq["id"])
    assert dup.status_code == 409
    assert dup.json()["detail"]["recent"][0]["id"] == first.json()["id"]
    assert (await new(sala12["id"], eq["id"], confirm=True)).status_code == 201
    # The team can correct the room; only rooms of the ticket's school
    tid = first.json()["id"]
    r = await client.patch(f"{api}/admin/tickets/{tid}", headers=people["tec"]["h"], json={"room_id": eq_rooms[0]["id"]})
    assert r.status_code == 200 and r.json()["room"]["id"] == eq_rooms[0]["id"]
    assert (await client.patch(f"{api}/admin/tickets/{tid}", headers=people["tec"]["h"], json={"room_id": vg_rooms[0]["id"]})).status_code == 400
    # Rooms are managed in the settings
    r = await client.post(f"{api}/rooms", headers=people["adm"]["h"], json={"school_id": eq["id"], "code": "EQ40", "name": "Sala 40"})
    assert r.status_code == 201
    assert (await client.post(f"{api}/rooms", headers=people["prof"]["h"], json={"school_id": eq["id"], "name": "X"})).status_code == 403
    assert (await client.delete(f"{api}/rooms/{r.json()['id']}", headers=people["adm"]["h"])).status_code == 204


async def test_room_list_can_be_loaded_into_a_school(client, people, api):
    r = await client.post(f"{api}/schools", headers=people["adm"]["h"], json={"name": "Escola Nova", "short_name": "Nova"})
    sid = r.json()["id"]
    lists = (await client.get(f"{api}/rooms/lists", headers=people["adm"]["h"])).json()
    assert {l["key"] for l in lists} == {"EQ", "VG", "PN"}
    r = await client.post(f"{api}/rooms/import", headers=people["adm"]["h"], json={"school_id": sid, "key": "PN"})
    assert r.json()["added"] == 31
    r = await client.post(f"{api}/rooms/import", headers=people["adm"]["h"], json={"school_id": sid, "key": "PN"})
    assert r.json()["added"] == 0   # loading again does not duplicate
    assert (await client.post(f"{api}/rooms/import", headers=people["prof"]["h"], json={"school_id": sid, "key": "PN"})).status_code == 403


async def test_category_can_require_a_room(client, people, api):
    cat = (await client.post(f"{api}/categories", headers=people["adm"]["h"], json={"name": "Projetores e quadros (teste)", "room_required": True})).json()
    assert cat["room_required"] is True
    schools = {s["name"]: s for s in (await client.get(f"{api}/schools", headers=people["prof"]["h"])).json()}
    eq = schools["Escola Eça de Queirós"]
    room = (await client.get(f"{api}/rooms", params={"school_id": eq["id"]}, headers=people["prof"]["h"])).json()[-1]
    body = {"title": "Projetor sem imagem", "description": "x", "category_id": cat["id"], "school_id": eq["id"]}
    r = await client.post(f"{api}/tickets", headers=people["prof"]["h"], json=body)
    assert r.status_code == 400 and "sala" in r.json()["detail"]
    assert (await client.post(f"{api}/tickets", headers=people["prof"]["h"], json={**body, "room_id": room["id"]})).status_code == 201
    # A school without rooms is never blocked
    empty = (await client.post(f"{api}/schools", headers=people["adm"]["h"], json={"name": "Escola Sem Salas", "short_name": "SS"})).json()
    assert (await client.post(f"{api}/tickets", headers=people["prof"]["h"], json={**body, "school_id": empty["id"]})).status_code == 201
    # Switched off again
    r = await client.patch(f"{api}/categories/{cat['id']}", headers=people["adm"]["h"], json={"room_required": False})
    assert r.status_code == 200 and r.json()["room_required"] is False
    assert (await client.post(f"{api}/tickets", headers=people["prof"]["h"], json=body)).status_code == 201


async def test_ticket_emails_say_school_and_room(client, people, api, monkeypatch):
    from app.config import settings
    from app.services import email_service
    sent = []

    class FakeMail:
        def __init__(self, conf): pass
        async def send_message(self, message): sent.append((message.subject, message.body))

    cats = (await client.get(f"{api}/categories", headers=people["adm"]["h"])).json()
    schools = {s["name"]: s for s in (await client.get(f"{api}/schools", headers=people["prof"]["h"])).json()}
    eq = schools["Escola Eça de Queirós"]
    room = next(r for r in (await client.get(f"{api}/rooms", params={"school_id": eq["id"]}, headers=people["prof"]["h"])).json() if r["code"] == "EQ36")
    tid = (await client.post(f"{api}/tickets", headers=people["prof"]["h"], json={
        "title": "Projetor com imagem esbatida", "description": "x", "category_id": cats[-1]["id"], "school_id": eq["id"],
        "room_id": room["id"], "confirm_duplicate": True})).json()["id"]
    monkeypatch.setattr(settings, "mail_server", "smtp.test")
    monkeypatch.setattr(email_service, "FastMail", FakeMail)
    monkeypatch.setattr(email_service, "_DIGEST_WINDOW_SECONDS", 0)
    monkeypatch.setattr(email_service, "_get_conf", lambda: None)
    await email_service.send_ticket_notification("prof@escola.pt", "commented", {"id": tid, "title": "Projetor", "author": "T", "comment": "Já vamos ver"})
    await email_service.send_ticket_email_now("tec@escola.pt", "status_request", {"id": tid, "title": "Projetor", "status": "open", "days": 8})
    await email_service.send_private_message("tec@escola.pt", {"id": tid, "title": "Projetor", "author": "A", "comment": "c"})
    assert len(sent) == 3
    for _, body in sent:
        assert "Escola Eça de Queirós" in body and "Sala 36 · EQ36" in body


async def test_access_requests_are_tickets(client, people, api, monkeypatch):
    """The "Sem acesso" form opens a ticket in its own category: routing rules, answers by email to the person,
    their replies by email, private messages… as for any ticket."""
    from app.config import settings
    from app.database import AsyncSessionLocal
    from app.services import email_ingest, email_service
    sent = []

    async def fake(to, event, data):
        sent.append((to, event, data))

    monkeypatch.setattr(settings, "mail_server", "smtp.test")
    monkeypatch.setattr(email_service, "send_ticket_notification", fake)
    monkeypatch.setattr(email_service, "send_ticket_email_now", fake)
    monkeypatch.setattr(email_service, "send_no_access_contact", lambda *a, **k: _noop())

    summary = (await client.get(f"{api}/access-requests/summary", headers=people["tec"]["h"])).json()
    cats = {c["kind"]: c["id"] for c in summary["categories"]}
    assert set(cats) == {"mail", "inovar"}
    assert (await client.get(f"{api}/access-requests/summary", headers=people["prof"]["h"])).status_code == 403
    # A routing rule for "Sem acesso ao Inovar" sends those requests to tec2
    r = await client.post(f"{api}/admin/routing-rules", headers=people["adm"]["h"], json={"category_id": cats["inovar"], "assignee_id": people["tec2"]["id"]})
    assert r.status_code == 201

    from app.services import rate_limit
    rate_limit._hits.clear()   # the form allows only a few requests per hour from one address
    form = {"profile": "aluno", "name": "Rayannah Sibindy Ibrahimo", "email": "ibrahimorayannah@gmail.com", "student_number": "a32399",
            "year": "11.º", "class_name": "e2", "school": "Secundária Eça de Queirós", "phone": "912000000",
            "message": "Não consigo aceder ao e-mail institucional nem ao Teams."}
    assert (await client.post(f"{api}/auth/no-access-contact", json=form)).status_code == 200
    assert (await client.post(f"{api}/auth/no-access-contact", json={**form, "kind": "inovar", "message": "Não entro no Inovar."})).status_code == 200
    lst = (await client.get(f"{api}/admin/tickets", params={"category_ids": [cats["mail"], cats["inovar"]], "size": 50}, headers=people["tec"]["h"])).json()
    mine = [t for t in lst["items"] if "Rayannah" in t["title"]]
    assert len(mine) == 2
    mail_t = next(t for t in mine if t["category"]["id"] == cats["mail"])
    inovar_t = next(t for t in mine if t["category"]["id"] == cats["inovar"])
    assert inovar_t["assignees"][0]["id"] == people["tec2"]["id"]          # routing rule
    assert mail_t["school"]["name"] == "Escola Eça de Queirós"             # school recognised from the text
    assert "aluno a32399, 11.º E2" in mail_t["title"]
    detail = (await client.get(f"{api}/tickets/{mail_t['id']}", headers=people["tec"]["h"])).json()
    assert detail["external_contact"]["student_number"] == "a32399" and detail["external_contact"]["phone"] == "912000000"
    assert ("ibrahimorayannah@gmail.com", "created") in [(to, ev) for to, ev, _ in sent]
    # The person is not offered as a user to assign or mention
    found = (await client.get(f"{api}/users/search", params={"q": "Rayannah"}, headers=people["tec"]["h"])).json()
    assert found == []

    # A public answer goes to the person by email; a private message stays among the team
    sent.clear()
    await client.post(f"{api}/tickets/{mail_t['id']}/comments", headers=people["tec"]["h"], json={"body": "Palavra-passe reposta."})
    assert ("ibrahimorayannah@gmail.com", "commented") in [(to, ev) for to, ev, _ in sent]
    r = await client.post(f"{api}/tickets/{mail_t['id']}/comments", headers=people["tec"]["h"],
                          json={"body": "Confirma na secretaria?", "private_to_ids": [people["tec2"]["id"]]})
    assert r.status_code == 201
    # Her reply by email comes back into the ticket
    msg = email_ingest._parse_graph_message({
        "subject": f"RE: [Ticket #{mail_t['id']}] {mail_t['title']} — Nova resposta",
        "from": {"emailAddress": {"address": "IbrahimoRayannah@gmail.com"}},
        "body": {"contentType": "text", "content": "Já consegui entrar, obrigada!"}, "internetMessageId": "<x1@gmail.com>"})
    async with AsyncSessionLocal() as db:
        await email_ingest._import_messages(db, [msg])
    bodies = [c["body"] for c in (await client.get(f"{api}/tickets/{mail_t['id']}", headers=people["tec"]["h"])).json()["comments"]]
    assert "Já consegui entrar, obrigada!" in bodies
    # Without email: the request still becomes a ticket, and nothing is ever emailed to the made-up address
    sent.clear()
    assert (await client.post(f"{api}/auth/no-access-contact", json={**form, "email": "", "name": "Aluno Sem Email"})).status_code == 200
    assert sent == []


async def _noop():
    return None


async def test_earlier_access_requests_are_imported_from_the_alert_emails(client, people, api, monkeypatch):
    from app.config import settings
    from app.services import email_ingest, email_service
    from app.api.v1 import access_requests

    def alert(name, email, msg):
        return email_service.jinja_env.get_template("no_access_contact.html").render(
            profile="Docente", is_student=False, name=name, email=email, phone="", school="Escola Eça de Queirós", message=msg)

    parsed = access_requests.parse_alert_email(alert("Bea Lopes", "bea@gmail.com", "Não entro no mail."))
    assert parsed["name"] == "Bea Lopes" and parsed["email"] == "bea@gmail.com" and parsed["message"] == "Não entro no mail."
    rs = access_requests.parse_alert_email(email_service.jinja_env.get_template("no_access_contact.html").render(
        profile="Aluno", is_student=True, name="Rayannah Sibindy Ibrahimo", student_number="a32399", year="11.º", class_name="E2",
        email="ibrahimorayannah@gmail.com", phone="912662260", school="Secundária Eça de Queirós", message="Podem ajudar?"))
    assert (rs["student_number"], rs["year"], rs["class_name"], rs["phone"]) == ("a32399", "11.º", "E2", "912662260")

    def msg(mid, when, name, email, text, replied=False):
        m = {"subject": f"[Helpdesk] Sem acesso ao mail institucional — {name}", "body": {"content": alert(name, email, text)},
             "receivedDateTime": when, "internetMessageId": mid, "lastModifiedDateTime": when}
        if replied:
            m["singleValueExtendedProperties"] = [{"id": "Integer 0x1081", "value": "102"}]
        return m

    inbox = [
        msg("<a1@x>", "2026-11-10T09:00:00Z", "Bea Lopes", "bea@gmail.com", "Não entro no mail."),
        msg("<a2@x>", "2026-11-10T09:05:00Z", "Bea Lopes", "bea@gmail.com", "Continuo sem conseguir!"),          # repeated
        msg("<a3@x>", "2026-11-11T10:00:00Z", "Carla Dias", "carla@gmail.com", "Esqueci a palavra-passe.", replied=True),  # answered in Outlook
        msg("<a4@x>", "2026-11-12T10:00:00Z", "Duarte Reis", "duarte@gmail.com", "Conta bloqueada."),
    ]
    sent_items = []   # emails sent from the mailbox (none yet)

    class Resp:
        def __init__(self, value): self.status_code, self._v = 200, value
        def json(self): return {"value": self._v}

    class FakeClient:
        def __init__(self, *a, **k): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def get(self, url, params=None, headers=None):
            return Resp(sent_items if "sentitems" in url else inbox)

    monkeypatch.setattr(settings, "mail_reply_provider", "graph")
    monkeypatch.setattr(settings, "azure_client_id", "c")
    monkeypatch.setattr(settings, "graph_mail_user", "helpdesk@escola.pt")
    monkeypatch.setattr(email_ingest, "_get_graph_token", lambda: "token")
    import httpx
    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)
    r = (await client.post(f"{api}/access-requests/import-previous", headers=people["tec"]["h"], json={"days": 365})).json()
    assert (r["added"], r["joined"], r["answered_skipped"]) == (2, 1, 1)

    async def ticket_of(name):
        lst = (await client.get(f"{api}/admin/tickets", params={"search": name, "size": 50}, headers=people["tec"]["h"])).json()["items"]
        return [t for t in lst if name in t["title"]]

    bea = await ticket_of("Bea Lopes")
    assert len(bea) == 1                                     # one ticket for both of her requests
    comments = (await client.get(f"{api}/tickets/{bea[0]['id']}", headers=people["tec"]["h"])).json()["comments"]
    assert "Continuo sem conseguir!" in comments[0]["body"]
    assert await ticket_of("Carla Dias") == []                # already answered: not imported
    # Later Duarte was answered from Outlook (an email to him in the sent items): running it again closes his ticket
    sent_items.append({"sentDateTime": "2026-11-12T11:00:00Z", "toRecipients": [{"emailAddress": {"address": "duarte@gmail.com"}}]})
    r = (await client.post(f"{api}/access-requests/import-previous", headers=people["tec"]["h"], json={"days": 365})).json()
    assert (r["added"], r["answered_closed"]) == (0, 1)
    assert (await ticket_of("Duarte Reis"))[0]["status"] == "closed"
    assert (await ticket_of("Bea Lopes"))[0]["status"] != "closed"


async def test_repeated_form_requests_join_one_ticket(client, people, api, monkeypatch):
    from app.config import settings
    from app.database import AsyncSessionLocal
    from app.services import access_service, rate_limit
    monkeypatch.setattr(settings, "mail_server", "")
    rate_limit._hits.clear()
    form = {"kind": "inovar", "profile": "aluno", "name": "Eva Matos", "email": "", "student_number": "a50001", "year": "7.º",
            "class_name": "A", "school": "Escola Eça de Queirós", "message": "Não entro no Inovar Alunos."}
    for text in ("Não entro no Inovar Alunos.", "Ainda não consigo, por favor!"):
        assert (await client.post(f"{api}/auth/no-access-contact", json={**form, "message": text})).status_code == 200
    lst = (await client.get(f"{api}/admin/tickets", params={"search": "Eva Matos", "size": 50}, headers=people["tec"]["h"])).json()["items"]
    assert len(lst) == 1
    # Repeats made before this check existed are joined by "arrumar"
    async with AsyncSessionLocal() as db:
        dup = await access_service.create_ticket(db, {**form, "message": "Terceira vez."}, "inovar")
    r = (await client.post(f"{api}/access-requests/tidy", headers=people["tec"]["h"])).json()
    assert r["merged"] >= 1
    assert (await client.get(f"{api}/tickets/{dup.id}", headers=people["tec"]["h"])).json()["status"] == "closed"


async def test_requests_of_the_previous_version_become_tickets(client, people, api):
    from app.database import AsyncSessionLocal
    from app.models.access_request import AccessRequest, AccessRequestMessage
    from app.services import access_service
    async with AsyncSessionLocal() as db:
        r = AccessRequest(profile="docente", name="Ana Lúcia Ferreira", email="ana.ferreira@gmail.com", school="Escola Básica Vasco da Gama",
                          message="Esqueci-me da palavra-passe.", status="answered")
        r.messages.append(AccessRequestMessage(author_id=people["tec"]["id"], kind="email", body="Reposta: abc123."))
        r.messages.append(AccessRequestMessage(author_id=people["tec"]["id"], kind="note", body="Confirmado com a secretaria."))
        db.add(r)
        await db.commit()
        rid = r.id
    async with AsyncSessionLocal() as db:
        assert await access_service.convert_old_requests(db) == 1
        assert await access_service.convert_old_requests(db) == 0   # once only
        tid = (await db.get(AccessRequest, rid)).ticket_id
    t = (await client.get(f"{api}/tickets/{tid}", headers=people["tec"]["h"])).json()
    assert t["status"] == "waiting_user" and t["school"]["name"] == "Escola Vasco da Gama"
    assert [(c["body"], c["is_internal"]) for c in t["comments"]] == [("Reposta: abc123.", False), ("Confirmado com a secretaria.", True)]


async def test_bulk_state_change(client, people, api):
    ids = [await _new_ticket(client, people, api, f"Em massa {i}") for i in range(3)]
    r = await client.patch(f"{api}/admin/tickets/bulk", headers=people["tec"]["h"], json={"ids": ids, "status": "closed"})
    assert r.status_code == 200, r.text
    for tid in ids:
        assert (await client.get(f"{api}/tickets/{tid}", headers=people["tec"]["h"])).json()["status"] == "closed"


async def test_admin_list_filters_several_states(client, people, api):
    tid = await _new_ticket(client, people, api, "Filtro de estados")
    await client.patch(f"{api}/admin/tickets/{tid}", headers=people["tec"]["h"], json={"status": "closed"})
    open_ids = [t["id"] for t in (await client.get(f"{api}/admin/tickets", params={"status_in": ["open", "assigned"], "size": 100}, headers=people["tec"]["h"])).json()["items"]]
    done_ids = [t["id"] for t in (await client.get(f"{api}/admin/tickets", params={"status_in": ["resolved", "closed"], "size": 100}, headers=people["tec"]["h"])).json()["items"]]
    assert tid not in open_ids and tid in done_ids
