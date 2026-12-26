"""What one decision of the officer means for the other signatures of the bid.

    An officer approves one signature.
      almost the same picture (SAME or more)  -> passes with it ("matched")
      looks like it (SIMILAR or more)         -> stays in review, with a hint
      a little like it (SHOWN or more)        -> shown beside it: the officer can tick it to
                                                 decide both at once
      different                               -> stays in review

Only an officer's own decision is passed on, never one that was itself passed on: A like B and
B like C must not make C like A. If a signature is also like one that the officer rejected, it
stays in review. The limits were measured on two real bids: two different persons reached at most
0.76. So a different person's signature does not pass by itself; the price is that a person's own
second signature by hand often has to be looked at.
"""

import re
import uuid
from collections.abc import Iterable, Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Bid, BidSignature, SignatureStatus, SignerSide

SAME = 0.88
SIMILAR = 0.76  # different persons can look almost this much alike
SHOWN = 0.66  # from here on they are saved, and shown to the officer to compare

PASSED_ON = {
    SignatureStatus.APPROVED: SignatureStatus.MATCHED,
    SignatureStatus.NOT_SIGNATURE: SignatureStatus.NOT_SIGNATURE,
}
BIDDER = re.compile(
    r"director|proprietor|partner|contractor|tenderer|bidder|signatory|authori", re.I
)
OF_A_FIRM = re.compile(r"proprietor|partner", re.I)
DEPARTMENT = re.compile(r"engineer|officer|commissioner|अभियंता|अधिकारी", re.I)


def side_of(label: str, page: str = "") -> SignerSide:
    """A first guess from the word next to the signature and the text of the page; the officer
    can change it."""
    if OF_A_FIRM.search(label) and "chartered accountant" in page.casefold():
        return SignerSide.OTHER  # the accountant signs as the proprietor of the audit firm
    if BIDDER.search(label):
        return SignerSide.BIDDER
    return SignerSide.DEPARTMENT if DEPARTMENT.search(label) else SignerSide.OTHER


async def signatures_of(
    session: AsyncSession, bid_id: uuid.UUID, *, lock: bool = False
) -> list[BidSignature]:
    """In the order of the pages. `lock`: they are going to be changed."""
    if lock:
        await session.execute(select(Bid.id).where(Bid.id == bid_id).with_for_update())
    query = (
        select(BidSignature)
        .where(BidSignature.bid_id == bid_id)
        .order_by(BidSignature.document_id, BidSignature.page, BidSignature.id)
        .execution_options(populate_existing=True)
    )
    return list(await session.scalars(query))


def pass_on(signatures: Sequence[BidSignature]) -> None:
    """Bring every signature that no officer decided in line with the ones an officer did."""
    decided = [s for s in signatures if s.decided_at and s.status is not SignatureStatus.REVIEW]
    for one in signatures:
        if one.decided_at:
            continue
        same = [d for d in decided if one.alike.get(str(d.id), 0) >= SAME]
        best = max(same, key=lambda d: one.alike[str(d.id)], default=None)
        if best is None or len({d.status for d in same}) > 1 or best.status not in PASSED_ON:
            one.status, one.matched_id = SignatureStatus.REVIEW, None
        else:
            one.status, one.matched_id, one.side = PASSED_ON[best.status], best.id, best.side


def similar_open(one: BidSignature, all_: Iterable[BidSignature]) -> list[BidSignature]:
    """For one in review: the others in review that look like it, the most alike first."""
    if one.status is not SignatureStatus.REVIEW:
        return []
    waiting = [s for s in all_ if s.status is SignatureStatus.REVIEW and str(s.id) in one.alike]
    return sorted(waiting, key=lambda s: -one.alike[str(s.id)])


def like_decided(one: BidSignature, all_: Iterable[BidSignature]) -> BidSignature | None:
    """For one in review: the approved or rejected signature it looks most like."""
    if one.status is not SignatureStatus.REVIEW:
        return None
    shown = (SignatureStatus.APPROVED, SignatureStatus.REJECTED)
    near = [
        s
        for s in all_
        if s.id != one.id and s.status in shown and one.alike.get(str(s.id), 0) >= SIMILAR
    ]
    return max(near, key=lambda s: one.alike[str(s.id)], default=None)
