from __future__ import annotations

import json
import uuid

import mlflow
from fastapi import APIRouter, BackgroundTasks, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .config import ROOT_DIR, AdminUser
from .db import DbSession, get_session_factory
from .models import (
    AdminThreadList,
    AdminThreadOut,
    HandoffStatus,
    HumanRequest,
    HumanRequestList,
    HumanRequestOut,
    HumanRequestUpdate,
    KbEntry,
    KbEntryCreate,
    KbEntryList,
    KbEntryOut,
    KbEntryUpdate,
    Message,
    MessageOut,
    Thread,
    UnansweredList,
    UnansweredOut,
    UnansweredQuestion,
    UnansweredReason,
    UnansweredUpdate,
    User,
)
from .providers import get_embeddings
from .tasks import reembed_entry

EMBED_BATCH_SIZE = 100


async def _get_or_404(session: AsyncSession, model, id: uuid.UUID):
    item = await session.get(model, id)
    if item is None:
        raise HTTPException(status_code=404, detail="Not found")
    return item


async def _paginate(session: AsyncSession, stmt, page: int, size: int):
    count_stmt = select(func.count()).select_from(stmt.order_by(None).subquery())
    total = (await session.execute(count_stmt)).scalar_one()
    result = await session.execute(stmt.offset((page - 1) * size).limit(size))
    return result, total


def _unanswered_out(q: UnansweredQuestion, title: str | None, email: str | None) -> UnansweredOut:
    return UnansweredOut.model_validate(q).model_copy(
        update={"user_email": email, "thread_title": title}
    )


def _handoff_out(hr: HumanRequest, title: str | None, email: str | None) -> HumanRequestOut:
    return HumanRequestOut.model_validate(hr).model_copy(
        update={"user_email": email, "thread_title": title}
    )


# ═══════════════════════════════════════════════════════════════
# Unanswered questions router
# ═══════════════════════════════════════════════════════════════

unanswered_router = APIRouter(tags=["admin"])


def _unanswered_select():
    return (
        select(UnansweredQuestion, Thread.title, User.email)
        .join(Thread, Thread.id == UnansweredQuestion.thread_id)
        .join(User, User.id == Thread.user_id)
    )


async def _fetch_unanswered(session: AsyncSession, qid: uuid.UUID):
    row = (
        await session.execute(_unanswered_select().where(UnansweredQuestion.id == qid))
    ).one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Not found")
    return row


@unanswered_router.get("", response_model=UnansweredList)
async def list_unanswered(
    _admin: AdminUser,
    session: DbSession,
    reason: UnansweredReason | None = Query(None),
    resolved: bool | None = None,
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
):
    stmt = _unanswered_select().order_by(
        UnansweredQuestion.created_at.desc(), UnansweredQuestion.id.desc()
    )
    if reason:
        stmt = stmt.where(UnansweredQuestion.reason == reason)
    if resolved is not None:
        stmt = stmt.where(UnansweredQuestion.resolved == resolved)
    result, total = await _paginate(session, stmt, page, size)
    items = [_unanswered_out(q, title, email) for q, title, email in result.all()]
    return UnansweredList(items=items, total=total, page=page, size=size)


@unanswered_router.get("/{qid}", response_model=UnansweredOut)
async def get_unanswered(qid: uuid.UUID, _admin: AdminUser, session: DbSession):
    q, title, email = await _fetch_unanswered(session, qid)
    return _unanswered_out(q, title, email)


@unanswered_router.patch("/{qid}", response_model=UnansweredOut)
async def update_unanswered(
    qid: uuid.UUID,
    body: UnansweredUpdate,
    _admin: AdminUser,
    session: DbSession,
):
    q = await _get_or_404(session, UnansweredQuestion, qid)
    if body.resolved is not None:
        q.resolved = body.resolved
    await session.commit()
    q, title, email = await _fetch_unanswered(session, qid)
    return _unanswered_out(q, title, email)


@unanswered_router.delete("/{qid}", status_code=204)
async def delete_unanswered(qid: uuid.UUID, _admin: AdminUser, session: DbSession):
    q = await _get_or_404(session, UnansweredQuestion, qid)
    await session.delete(q)
    await session.commit()
    return None


# ═══════════════════════════════════════════════════════════════
# Knowledge base router
# ═══════════════════════════════════════════════════════════════

kb_router = APIRouter(tags=["admin"])


def _kb_out(entry: KbEntry) -> KbEntryOut:
    return KbEntryOut(
        id=entry.id,
        category=entry.category,
        title=entry.title,
        content=entry.content,
        updated_at=entry.updated_at,
        has_embedding=entry.embedding is not None,
    )


async def _reembed_background(entry_id: uuid.UUID) -> None:
    async with get_session_factory()() as bg_session:
        await reembed_entry(entry_id, bg_session)


@kb_router.get("", response_model=KbEntryList)
async def list_kb(
    _admin: AdminUser,
    session: DbSession,
    category: str | None = Query(None),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
):
    stmt = select(KbEntry).order_by(KbEntry.updated_at.desc(), KbEntry.id.desc())
    if category:
        stmt = stmt.where(KbEntry.category == category)
    result, total = await _paginate(session, stmt, page, size)
    items = [_kb_out(entry) for entry in result.scalars().all()]
    return KbEntryList(items=items, total=total, page=page, size=size)


@kb_router.get("/{kid}", response_model=KbEntryOut)
async def get_kb_entry(kid: uuid.UUID, _admin: AdminUser, session: DbSession):
    return _kb_out(await _get_or_404(session, KbEntry, kid))


@kb_router.post("", response_model=KbEntryOut, status_code=201)
async def create_kb_entry(
    body: KbEntryCreate,
    background_tasks: BackgroundTasks,
    _admin: AdminUser,
    session: DbSession,
):
    entry = KbEntry(category=body.category, title=body.title, content=body.content)
    entry.fts = func.to_tsvector("portuguese", entry.title + " " + entry.content)
    session.add(entry)
    await session.commit()
    await session.refresh(entry)
    background_tasks.add_task(_reembed_background, entry.id)
    return _kb_out(entry)


@kb_router.patch("/{kid}", response_model=KbEntryOut)
async def update_kb_entry(
    kid: uuid.UUID,
    body: KbEntryUpdate,
    background_tasks: BackgroundTasks,
    _admin: AdminUser,
    session: DbSession,
):
    entry = await _get_or_404(session, KbEntry, kid)
    if body.category is not None:
        entry.category = body.category
    if body.title is not None:
        entry.title = body.title
    if body.content is not None:
        entry.content = body.content
        entry.embedding = None
    if body.title is not None or body.content is not None:
        entry.fts = func.to_tsvector("portuguese", entry.title + " " + entry.content)
    await session.commit()
    await session.refresh(entry)
    if body.content is not None:
        background_tasks.add_task(_reembed_background, entry.id)
    return _kb_out(entry)


@kb_router.delete("/{kid}", status_code=204)
async def delete_kb_entry(kid: uuid.UUID, _admin: AdminUser, session: DbSession):
    entry = await _get_or_404(session, KbEntry, kid)
    await session.delete(entry)
    await session.commit()
    return None


# ═══════════════════════════════════════════════════════════════
# Human handoff router
# ═══════════════════════════════════════════════════════════════

handoff_router = APIRouter(tags=["admin"])


def _handoff_select():
    return (
        select(HumanRequest, Thread.title, User.email)
        .join(Thread, Thread.id == HumanRequest.thread_id)
        .join(User, User.id == Thread.user_id)
    )


async def _fetch_handoff(session: AsyncSession, hrid: uuid.UUID):
    row = (await session.execute(_handoff_select().where(HumanRequest.id == hrid))).one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Not found")
    return row


@handoff_router.get("", response_model=HumanRequestList)
async def list_handoffs(
    _admin: AdminUser,
    session: DbSession,
    status: HandoffStatus | None = Query(None),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
):
    stmt = _handoff_select().order_by(HumanRequest.created_at.desc(), HumanRequest.id.desc())
    if status:
        stmt = stmt.where(HumanRequest.status == status)
    result, total = await _paginate(session, stmt, page, size)
    items = [_handoff_out(hr, title, email) for hr, title, email in result.all()]
    return HumanRequestList(items=items, total=total, page=page, size=size)


@handoff_router.get("/{hrid}", response_model=HumanRequestOut)
async def get_handoff(hrid: uuid.UUID, _admin: AdminUser, session: DbSession):
    hr, title, email = await _fetch_handoff(session, hrid)
    return _handoff_out(hr, title, email)


@handoff_router.patch("/{hrid}", response_model=HumanRequestOut)
async def update_handoff(
    hrid: uuid.UUID,
    body: HumanRequestUpdate,
    _admin: AdminUser,
    session: DbSession,
):
    hr = await _get_or_404(session, HumanRequest, hrid)
    if body.status is not None:
        hr.status = body.status
    await session.commit()
    hr, title, email = await _fetch_handoff(session, hrid)
    return _handoff_out(hr, title, email)


@handoff_router.delete("/{hrid}", status_code=204)
async def delete_handoff(hrid: uuid.UUID, _admin: AdminUser, session: DbSession):
    hr = await _get_or_404(session, HumanRequest, hrid)
    await session.delete(hr)
    await session.commit()
    return None


# ═══════════════════════════════════════════════════════════════
# KB seeding
# ═══════════════════════════════════════════════════════════════


@mlflow.trace(span_type="TASK")
async def seed_kb(session: AsyncSession) -> int:
    seed_path = ROOT_DIR / "apps" / "api" / "seed" / "mission_br.json"
    if not seed_path.exists():
        return 0
    entries = json.loads(seed_path.read_text(encoding="utf-8"))
    added = 0
    for entry in entries:
        existing = (
            await session.execute(select(KbEntry.id).where(KbEntry.title == entry["title"]))
        ).scalar_one_or_none()
        if existing:
            continue
        session.add(KbEntry(category=entry["category"], title=entry["title"], content=entry["content"]))
        added += 1
    await session.commit()

    unembedded = list(
        (await session.execute(select(KbEntry).where(KbEntry.embedding.is_(None)))).scalars().all()
    )
    embeddings = get_embeddings()
    for i in range(0, len(unembedded), EMBED_BATCH_SIZE):
        batch = unembedded[i : i + EMBED_BATCH_SIZE]
        vectors = await embeddings.aembed_documents([entry.content for entry in batch])
        for entry, vector in zip(batch, vectors):
            entry.embedding = vector
            entry.fts = func.to_tsvector("portuguese", entry.title + " " + entry.content)
        await session.commit()
    return added


# ═══════════════════════════════════════════════════════════════
# Admin threads router
# ═══════════════════════════════════════════════════════════════

threads_router = APIRouter(tags=["admin"])


@threads_router.get("", response_model=AdminThreadList)
async def list_all_threads(
    _admin: AdminUser,
    session: DbSession,
    user_id: uuid.UUID | None = Query(None),
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=100),
):
    stmt = (
        select(Thread, User.email)
        .join(User, User.id == Thread.user_id)
        .order_by(Thread.updated_at.desc(), Thread.id.desc())
    )
    if user_id:
        stmt = stmt.where(Thread.user_id == user_id)
    result, total = await _paginate(session, stmt, page, size)
    items = [
        AdminThreadOut(id=t.id, title=t.title, user_email=email or "—", updated_at=t.updated_at)
        for t, email in result.all()
    ]
    return AdminThreadList(items=items, total=total, page=page, size=size)


@threads_router.get("/{thread_id}/messages", response_model=list[MessageOut])
async def get_admin_thread_messages(
    thread_id: uuid.UUID,
    _admin: AdminUser,
    session: DbSession,
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
):
    await _get_or_404(session, Thread, thread_id)
    stmt = (
        select(Message)
        .where(Message.thread_id == thread_id)
        .order_by(Message.created_at.asc(), Message.id.asc())
        .offset(offset)
        .limit(limit)
    )
    messages = (await session.execute(stmt)).scalars().all()
    return [MessageOut.model_validate(message) for message in messages]
