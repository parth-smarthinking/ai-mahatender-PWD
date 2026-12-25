"""Signatures: found by code, compared by looks, decided by an officer. All drawn by the test."""

import io
import uuid
from datetime import UTC, datetime
from typing import Any

import cv2
import httpx
import numpy as np
import pytest
from PIL import Image
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.jobs import find_signatures as job
from app.jobs.runner import SessionFactory
from app.models import (
    AuditLog,
    Bid,
    BidSignature,
    BidStatus,
    Document,
    DocumentStatus,
    Job,
    JobStatus,
    SignatureStatus,
    SignerSide,
    UserRole,
)
from app.services.highlights import Word
from app.services.jobs import new_job
from app.services.signature_review import SAME, SIMILAR, pass_on, side_of
from app.services.signatures import Picture, find_signatures, likeness, strokes_of
from app.services.storage import Storage
from tests.conftest import RecordingQueue
from tests.helpers import auth, make_department, make_user
from tests.test_officer_flow import Flow, officer_flow

BLUE = (35, 50, 160)
WIDTH, HEIGHT = 1414, 2000


def scribble(seed: int) -> Any:
    """The points of a made-up signature, about 260 x 110 pixels."""
    rng = np.random.default_rng(seed)
    t = np.linspace(0, 1, 400)
    waves = rng.uniform(2, 7, 3)
    x = 260 * t + 22 * np.sin(2 * np.pi * waves[0] * t + rng.uniform(0, 6))
    y = 55 + 30 * np.sin(2 * np.pi * waves[1] * t + rng.uniform(0, 6))
    y += 20 * np.sin(2 * np.pi * waves[2] * t + rng.uniform(0, 6))
    return np.stack([x, y], 1)


def paper() -> Picture:
    return np.full((HEIGHT, WIDTH, 3), 250, np.uint8)


def sign(page: Picture, seed: int, x: int = 700, y: int = 1200, colour: Any = BLUE) -> None:
    points = np.rint(scribble(seed) + np.array([x, y])).astype(np.int32)
    cv2.polylines(page, [points.reshape(-1, 1, 2)], False, colour, 4, cv2.LINE_AA)


def stamp(page: Picture, x: int = 400, y: int = 900) -> None:
    for radius in (95, 70):
        cv2.circle(page, (x, y), radius, (90, 60, 170), 4, cv2.LINE_AA)
    cv2.putText(page, "MUMBAI", (x - 52, y + 8), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (90, 60, 170), 2)


def word(text: str, x: int, y: int) -> Word:
    return Word(text, (x / WIDTH, y / HEIGHT, (x + 120) / WIDTH, (y + 26) / HEIGHT), 0)


def as_pdf(*pages: Picture) -> bytes:
    images = [Image.fromarray(page) for page in pages]
    out = io.BytesIO()
    images[0].save(out, "PDF", save_all=True, append_images=images[1:], resolution=170, quality=95)
    return out.getvalue()


def test_finds_the_signature_and_not_the_stamp() -> None:
    page = paper()
    sign(page, 1)
    stamp(page)
    cv2.rectangle(page, (100, 300), (500, 420), BLUE, 3)  # a box of a form
    found = find_signatures(page, [word("Director", 760, 1330)])
    assert len(found) == 1
    assert found[0].label == "Director" and not found[0].black
    assert abs(found[0].x - 700) < 40 and abs(found[0].y - 1200) < 40


def test_a_big_signature_over_a_notarys_words_stays_whole() -> None:
    """Its loops and the words around them have ink all the way round, like a stamp."""
    page = paper()
    for (x, y), size, tilt in (((690, 1250), (190, 62), 8), ((700, 1235), (62, 48), 20),
                               ((760, 1205), (50, 36), 0), ((815, 1205), (24, 34), 0)):  # fmt: skip
        cv2.ellipse(page, (x, y), size, tilt, 0, 360, BLUE, 3, cv2.LINE_AA)
    cv2.line(page, (480, 1200), (740, 1235), BLUE, 3, cv2.LINE_AA)
    lines = ("BEFORE ME", "K. S. SINGH", "NOTARY", "Government of India", "Greater Mumbai Dist")
    for text, y in zip(lines, (1160, 1240, 1275, 1325, 1360), strict=True):
        cv2.putText(page, text, (570, y), cv2.FONT_HERSHEY_SIMPLEX, 0.95, (90, 60, 170), 3)
    found = find_signatures(page, [word("NOTARY", 600, 1250)])
    whole = max(found, key=lambda f: f.w * f.h)
    assert whole.x <= 510 and whole.x + whole.w >= 870


def test_a_black_signature_needs_a_word_that_says_so() -> None:
    page = paper()
    sign(page, 1, colour=(20, 20, 20))
    assert find_signatures(page, []) == []
    assert find_signatures(page, [word("Notary", 760, 1330)])[0].black
    assert find_signatures(paper(), [word("Director", 760, 1330)]) == []


def strokes(seed: int, thick: int = 4, turn: float = 0.0, size: float = 1.0) -> Picture:
    ink = np.zeros((500, 700), np.uint8)
    points = scribble(seed)
    middle = points.mean(0)
    cos, sin = np.cos(turn) * size, np.sin(turn) * size
    points = (points - middle) @ np.array([[cos, sin], [-sin, cos]]) + (350, 250)
    cv2.polylines(ink, [np.rint(points).astype(np.int32).reshape(-1, 1, 2)], False, 1, thick)
    return strokes_of(ink)


def test_likeness() -> None:
    first = strokes(1)
    assert likeness(first, first) == 1.0
    assert likeness(first, strokes(1, thick=6, turn=0.05, size=0.8)) >= SAME
    others = [likeness(first, strokes(seed)) for seed in range(2, 30)]
    assert max(others) < SIMILAR
    assert likeness(first, np.zeros_like(first)) == 0.0
    # Pairs below the limit may be given up early, never pairs above it
    assert likeness(first, strokes(1, turn=0.05), SIMILAR) >= SAME


@pytest.mark.parametrize(
    ("label", "side"),
    [
        ("Director", SignerSide.BIDDER),
        ("Authorised", SignerSide.BIDDER),
        ("Engineer", SignerSide.DEPARTMENT),
        ("अभियंता", SignerSide.DEPARTMENT),
        ("Notary", SignerSide.OTHER),
        ("", SignerSide.OTHER),
    ],
)
def test_side(label: str, side: SignerSide) -> None:
    assert side_of(label) is side


def test_the_accountant_is_not_the_bidder() -> None:
    assert side_of("Proprietor") is SignerSide.BIDDER
    assert side_of("Proprietor", "Desai & Co, Chartered Accountants") is SignerSide.OTHER
    assert side_of("Director", "Desai & Co, Chartered Accountants") is SignerSide.BIDDER


def row(status: SignatureStatus = SignatureStatus.REVIEW, decided: bool = False) -> BidSignature:
    when = datetime(2026, 12, 24, tzinfo=UTC) if decided else None
    return BidSignature(
        id=uuid.uuid4(), status=status, side=SignerSide.OTHER, alike={}, decided_at=when
    )


def alike(a: BidSignature, b: BidSignature, value: float) -> None:
    a.alike, b.alike = {**a.alike, str(b.id): value}, {**b.alike, str(a.id): value}


def test_only_an_officers_own_decision_is_passed_on() -> None:
    a, b, c, d = row(SignatureStatus.APPROVED, True), row(), row(), row()
    a.side = SignerSide.DEPARTMENT
    alike(a, b, SAME)
    alike(b, c, 0.99)  # like b, but b was not decided by an officer
    alike(a, d, SAME - 0.01)
    pass_on([a, b, c, d])
    assert (b.status, b.matched_id, b.side) == (SignatureStatus.MATCHED, a.id, a.side)
    assert c.status is d.status is SignatureStatus.REVIEW
    # The officer takes the approval back: the other one goes back to review too
    a.status = SignatureStatus.REVIEW
    pass_on([a, b, c, d])
    assert (b.status, b.matched_id) == (SignatureStatus.REVIEW, None)


def test_a_rejected_one_is_never_passed() -> None:
    good, bad, new = row(SignatureStatus.APPROVED, True), row(SignatureStatus.REJECTED, True), row()
    alike(good, new, 0.95)
    alike(bad, new, 0.90)
    pass_on([good, bad, new])
    assert new.status is SignatureStatus.REVIEW
    held = row(SignatureStatus.REVIEW, True)  # put back in review by the officer
    alike(good, held, 1.0)
    pass_on([good, held])
    assert held.status is SignatureStatus.REVIEW


def pages_of_a_bid() -> bytes:
    """Page 1 and 2: the same signature. Page 3: another one. Page 4: only a stamp."""
    first, again, other, stamped = paper(), paper(), paper(), paper()
    sign(first, 1)
    sign(again, 1, x=300, y=500)
    sign(other, 5)
    stamp(stamped)
    return as_pdf(first, again, other, stamped)


async def add_file(flow: Flow, session: AsyncSession, data: bytes) -> Document:
    response = await flow.api.post(
        f"{flow.bid}/documents",
        headers=flow.headers,
        files={"file": ("signed.pdf", data, "application/pdf")},
    )
    body = response.raise_for_status().json()
    await flow.run(body["job_id"])
    document = await session.get(Document, uuid.UUID(body["document"]["id"]))
    assert document is not None
    return document


async def search(flow: Flow, queue: RecordingQueue) -> list[dict[str, Any]]:
    before = len(queue.job_ids)
    started = await flow.ok("POST", f"{flow.bid}/signatures/find")
    assert started["state"] == "running"
    for job_id in queue.job_ids[before:]:
        assert await flow.run(str(job_id)) is JobStatus.SUCCEEDED
    done = await flow.ok("GET", f"{flow.bid}/signatures")
    assert done["state"] == "done"
    return list(done["signatures"])


async def test_an_officer_approves_one_and_the_same_ones_pass(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
    queue: RecordingQueue,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    flow, evaluator = await officer_flow(api, db_session, session_factory, test_storage)
    path = f"{flow.bid}/signatures"
    assert await flow.ok("GET", path) == {"state": "none", "percent": 100, "signatures": []}
    assert (await flow.call("POST", f"{path}/find")).status_code == 409  # no file yet
    document = await add_file(flow, db_session, pages_of_a_bid())
    file_id = document.id

    found = await search(flow, queue)
    assert [s["page"] for s in found] == [1, 2, 3]
    assert {s["status"] for s in found} == {"review"}  # nothing passes by itself
    assert [s["would_pass"] for s in found] == [1, 1, 0]
    first, again, other = (f"{path}/{s['id']}" for s in found)

    # Its picture
    seen = await flow.call("GET", f"{first}/picture")
    assert seen.headers["content-type"] == "image/jpeg"
    with Image.open(io.BytesIO(seen.content)) as image:
        assert image.width > 150

    # Approve one: the same picture passes with it, the other person's stays
    body = {"status": "approved", "side": "department"}
    after = (await flow.ok("PUT", first, body))["signatures"]
    assert [s["status"] for s in after] == ["approved", "matched", "review"]
    assert after[1]["like"]["page"] == 1 and after[1]["like"]["alike"] >= SAME
    assert [s["side"] for s in after] == ["department", "department", "other"]
    assert [s["by_officer"] for s in after] == [True, False, False]
    audit = await db_session.scalar(select(AuditLog).where(AuditLog.action == "signature.approved"))
    assert audit is not None and audit.after is not None
    assert [s["page"] for s in audit.after["with_it"]] == [2]

    # Search again: the decision is kept, nothing is doubled, the same one passes again
    kept = await search(flow, queue)
    assert [s["status"] for s in kept] == ["approved", "matched", "review"]
    assert kept[0]["id"] == found[0]["id"]
    again, other = (f"{path}/{s['id']}" for s in kept[1:])

    # The officer can put a passed one back; it does not pass by itself again
    put_back = (await flow.ok("PUT", again, {"status": "review"}))["signatures"]
    assert [s["status"] for s in put_back] == ["approved", "review", "review"]
    wrong = (await flow.ok("PUT", again, {"status": "rejected"}))["signatures"]
    assert wrong[1]["status"] == "rejected"
    assert (await flow.ok("PUT", other, {"status": "not_signature"}))["signatures"][2][
        "status"
    ] == "not_signature"

    # The rules around it
    assert (await flow.call("GET", path, headers=evaluator)).status_code == 200
    denied = await flow.call("PUT", other, {"status": "approved"}, headers=evaluator)
    assert denied.status_code == 403
    assert (await flow.call("PUT", other, {"status": "matched"})).status_code == 422
    assert (await flow.call("PUT", f"{path}/{uuid.uuid4()}", body)).status_code == 404
    elsewhere = await make_department(db_session, "PWD_ELSE")
    await make_user(db_session, "else@pwd.test", UserRole.TENDER_OFFICER, elsewhere)
    stranger = await auth(api, "else@pwd.test")
    for method, url in (("GET", path), ("GET", f"{first}/picture"), ("POST", f"{path}/find")):
        assert (await flow.call(method, url, headers=stranger)).status_code == 404

    # Another bid's signature is not found through this bid
    mine = flow.bid
    await flow.add_bid("BID-2", "Other Electricals")
    foreign = f"{flow.bid}/signatures/{found[0]['id']}"
    assert (await flow.call("PUT", foreign, body)).status_code == 404
    assert (await flow.call("GET", f"{foreign}/picture")).status_code == 404

    # A final result closes them
    bid = await db_session.get(Bid, uuid.UUID(mine.rsplit("/", 1)[-1]))
    assert bid is not None
    bid.status = BidStatus.QUALIFIED
    await db_session.commit()
    assert (await flow.call("PUT", first, {"status": "review"})).status_code == 409
    assert (await flow.call("POST", f"{path}/find")).status_code == 409
    bid.status = BidStatus.UNDER_EVALUATION
    await db_session.commit()

    # If the search fails, the file itself is as good as before
    def broken(*_: Any) -> None:
        raise ValueError("cannot draw")

    monkeypatch.setattr(job, "draw_page", broken)
    failing = new_job(db_session, job.KIND, {"document_id": str(file_id)})
    await db_session.commit()
    assert await flow.run(str(failing.id)) is JobStatus.FAILED
    await db_session.refresh(document)
    assert document.status is DocumentStatus.PROCESSED
    assert (await flow.ok("GET", path))["state"] == "failed"

    # They go with their file
    flow.bid = mine
    gone = await flow.call("DELETE", f"{mine}/documents/{file_id}")
    assert gone.is_success
    assert (await flow.ok("GET", path))["signatures"] == []


async def test_look_alikes_can_be_ticked_and_decided_together(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
    queue: RecordingQueue,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    path = f"{flow.bid}/signatures"
    pages = [paper() for _ in range(3)]
    for page, seed in zip(pages, (1, 5, 7), strict=True):
        sign(page, seed)
    await add_file(flow, db_session, as_pdf(*pages))
    ids = [uuid.UUID(s["id"]) for s in await search(flow, queue)]
    a, b, c = [await db_session.get(BidSignature, one) for one in ids]
    assert a and b and c
    await db_session.refresh(a)
    alike(a, b, 0.7)  # not enough to pass, enough to be shown
    alike(a, c, 0.68)
    await db_session.commit()
    first = (await flow.ok("GET", path))["signatures"][0]
    assert [(s["page"], s["alike"]) for s in first["similar"]] == [(2, 0.7), (3, 0.68)]

    one, also = f"{path}/{ids[0]}", [str(ids[1])]
    unknown = {"status": "approved", "also": [str(uuid.uuid4())]}
    assert (await flow.call("PUT", one, unknown)).status_code == 404
    body = {"status": "approved", "side": "bidder", "also": also}
    after = (await flow.ok("PUT", one, body))["signatures"]
    assert [s["status"] for s in after] == ["approved", "approved", "review"]
    assert [s["by_officer"] for s in after] == [True, True, False]
    assert (await flow.call("PUT", f"{path}/{ids[2]}", body)).status_code == 409  # b is decided
    audit = await db_session.scalar(select(AuditLog).where(AuditLog.action == "signature.approved"))
    assert audit is not None and audit.after is not None
    assert [s["page"] for s in audit.after["ticked"]] == [2]


async def test_a_new_file_with_an_approved_signature_passes(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
    queue: RecordingQueue,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    page, more = paper(), paper()
    sign(page, 1)
    sign(more, 1, x=200, y=1500)
    sign(more, 7, x=900, y=700)
    first = (await add_file(flow, db_session, as_pdf(page))).id
    (one,) = await search(flow, queue)
    await flow.ok("PUT", f"{flow.bid}/signatures/{one['id']}", {"status": "approved"})
    second = (await add_file(flow, db_session, as_pdf(more))).id
    later = {(s["document_id"], s["status"]) for s in await search(flow, queue)}
    assert later == {
        (str(first), "approved"),
        (str(second), "matched"),
        (str(second), "review"),
    }
    # The approved one's file is deleted: what passed with it needs an officer again
    assert (await flow.call("DELETE", f"{flow.bid}/documents/{first}")).is_success
    left = (await flow.ok("GET", f"{flow.bid}/signatures"))["signatures"]
    assert {s["status"] for s in left} == {"review"} and len(left) == 2


async def test_the_search_starts_by_itself_once(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    document = await add_file(flow, db_session, as_pdf(paper()))
    for _ in range(2):  # the words are read twice: after the parts, and after the details
        words = new_job(db_session, "document.page_words", {"document_id": str(document.id)})
        await db_session.commit()
        assert await flow.run(str(words.id)) is JobStatus.SUCCEEDED
    jobs = await db_session.scalars(select(Job).where(Job.kind == job.KIND))
    assert len(list(jobs)) == 1
