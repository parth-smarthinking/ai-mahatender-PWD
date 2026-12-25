"""Checks one bidder's documents against a confirmed checklist.

Facts come from two places: what the AI read from the file, and what the officer answered.
An officer's answer always wins. A fact that is missing or unclear is never guessed: the
check becomes UNCLEAR and lists the questions the officer can answer ("questions" in the
result's details).
"""

import re
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from app.criteria.checks import TenderFacts, share, years_before
from app.criteria.rules import (
    RULES,
    BidFacts,
    DocFacts,
    Outcome,
    Reader,
    Unclear,
    other_firm,
    other_name,
    rupees,
    same_firm,
)
from app.models import Criterion, ResultStatus

IST = timezone(timedelta(hours=5, minutes=30))

# What an officer may be asked about each kind of document, in the order it is shown.
FACT_FIELDS: dict[str, tuple[str, ...]] = {
    "electrical_contractor_licence": ("valid_upto",),
    "supervisor_competency_certificate": ("valid_upto",),
    "pwd_registration_certificate": ("category", "registration_class", "valid_upto"),
    "gst_registration_certificate": ("gstin",),
    "pan_details": ("pan", "name"),
    "bid_capacity_statement": ("max_turnover_inr", "total_commitments_inr"),
    "work_completion_certificate": (
        "name_of_work",
        "work_reference",
        "completed_value_inr",
        "completion_date",
        "qualifying_work",
    ),
    "tender_fee_receipt": ("payment_confirmed", "paid_amount_inr", "paid_at"),
    "emd_receipt": ("payment_confirmed", "paid_amount_inr", "paid_at"),
    "emd_exemption": ("exemption_verified",),
}
READ_AS = {"registration_class": "class"}  # question name -> name the rules use

RECEIPTS = ("tender_fee_receipt", "emd_receipt")
# The tender portal shows both payments on one page: each part has its own field.
PARTS = {"tender_fee_receipt": "tender_fee_paid_inr", "emd_receipt": "emd_paid_inr"}
BANK_CHARGE = Decimal("0.02")  # a bank statement shows the payment with the bank's charge

PAID = {"success", "successful", "succeeded", "completed", "complete", "paid", "settled"}
NOT_PAID = {
    "failed",
    "failure",
    "unsuccessful",
    "declined",
    "rejected",
    "cancelled",
    "canceled",
    "refunded",
}


@dataclass
class AskingReader(Reader):
    """A Reader that also notes what to ask the officer when a fact can't be used."""

    questions: list[dict[str, str]] = field(default_factory=list)

    def clear(self, doc: DocFacts, name: str) -> bool:
        return self.has(doc, name)

    def ask(self, doc: DocFacts, unusable: str) -> None:
        """Ask for `unusable`, and for anything else missing from this file, in one go."""
        if not doc.read:
            return  # the file can't be opened, so nobody can read the answer from it
        for question in FACT_FIELDS.get(doc.doc_type or "", ()):
            name = READ_AS.get(question, question)
            needed = not self.clear(doc, name)
            if name == "payment_confirmed":  # the receipt's own status usually settles it
                needed = needed and not self.clear(doc, "payment_status")
            elif name == "qualifying_work":  # the AI usually judges this
                needed = needed and doc.similar_work is None
            row = {"document_id": doc.document_id, "filename": doc.filename, "field": question}
            if (needed or name == unusable) and row not in self.questions:
                self.questions.append(row)

    def value(self, doc: DocFacts, name: str, label: str) -> Any:
        try:
            return super().value(doc, name, label)
        except Unclear:
            self.ask(doc, name)
            raise

    def date(self, doc: DocFacts, name: str, label: str) -> date:
        try:
            return super().date(doc, name, label)
        except Unclear:
            self.ask(doc, name)
            raise

    def money(self, doc: DocFacts, name: str, label: str) -> Decimal:
        try:
            return super().money(doc, name, label)
        except Unclear:
            self.ask(doc, name)
            raise

    def stop(self, doc: DocFacts, name: str, reason: str) -> Unclear:
        self.ask(doc, name)
        return Unclear(reason)


def _missing(kinds: list[str], complete: bool) -> Outcome:
    state = ResultStatus.NOT_MET if complete else ResultStatus.UNCLEAR
    names = ", ".join(kind.replace("_", " ") for kind in kinds)
    return Outcome(state, f"No file found for: {names}")


def _documents(
    criterion: Criterion, bid: BidFacts, reader: AskingReader, complete: bool
) -> Outcome:
    missing = [kind for kind in criterion.evidence_doc_types if not bid.of_type(kind)]
    if missing:
        return _missing(missing, complete)
    for kind in criterion.evidence_doc_types:
        doc = reader.one(bid, kind, kind.replace("_", " "))
        reader.value(doc, "reviewed_document", "File")
    return Outcome(ResultStatus.MET, "All required documents were submitted")


def _statement(doc: DocFacts, bid: BidFacts, reader: AskingReader) -> DocFacts | None:
    """The bidder's bank statement that shows the payment of this receipt: portal receipts
    often print neither the payer nor the time."""
    if not reader.clear(doc, "paid_amount_inr"):
        return None
    total = reader.money(doc, "paid_amount_inr", "Paid amount")
    for other in (d for kind in RECEIPTS for d in bid.of_type(kind) if d is not doc):
        if not (reader.clear(other, "payer_name") and reader.clear(other, "paid_amount_inr")):
            continue
        debited = Decimal(str(other.fields["paid_amount_inr"]["value"]))
        payer = str(other.fields["payer_name"]["value"])
        near = total <= debited <= total * (1 + BANK_CHARGE)
        if near and same_firm(payer, bid, reader.low_confidence):
            return other
    return None


def _payment_succeeded(doc: DocFacts, bid: BidFacts, reader: AskingReader) -> bool:
    if reader.clear(doc, "payment_confirmed"):  # the officer's answer
        return reader.value(doc, "payment_confirmed", "Payment confirmed") is True
    if not reader.clear(doc, "payment_status"):
        raise reader.stop(
            doc, "payment_confirmed", f"Check whether the payment in {doc.filename} succeeded"
        )
    words = set(str(reader.value(doc, "payment_status", "Payment status")).lower().split())
    if words & NOT_PAID:
        return False
    if not words & PAID or "not" in words:
        raise reader.stop(
            doc, "payment_confirmed", f"Check whether the payment in {doc.filename} succeeded"
        )
    if not reader.clear(doc, "payer_name") and (paid_from := _statement(doc, bid, reader)):
        reader.value(paid_from, "payer_name", "Payer")
        return True
    if not reader.clear(doc, "payer_name"):
        raise reader.stop(
            doc, "payment_confirmed", f"Check that the payment in {doc.filename} is by this bidder"
        )
    payer = str(reader.value(doc, "payer_name", "Payer"))
    if not same_firm(payer, bid, reader.low_confidence):
        raise reader.stop(
            doc,
            "payment_confirmed",
            f"Payer '{payer}' differs from the bidder '{bid.company_name}'",
        )
    return True


def _for_this_tender(doc: DocFacts, deadline: datetime, reader: AskingReader) -> None:
    """A receipt that clearly belongs to an older tender is for the officer to judge."""
    if reader.clear(doc, "payment_confirmed"):
        return  # the officer looked at it
    reference = str((doc.fields.get("tender_reference") or {}).get("value") or "")
    year = re.match(r"\s*(20\d\d)_", reference)
    if reader.clear(doc, "tender_reference") and year and int(year[1]) < deadline.year - 1:
        raise reader.stop(
            doc, "payment_confirmed", f"{doc.filename} is for tender {reference}, not this one"
        )
    paid = str((doc.fields.get("paid_at") or {}).get("value") or "")[:10]
    oldest = (deadline - timedelta(days=365)).date().isoformat()
    full_date = re.fullmatch(r"\d{4}-\d\d-\d\d", paid)
    if reader.clear(doc, "paid_at") and full_date and paid < oldest:
        raise reader.stop(
            doc,
            "payment_confirmed",
            f"{doc.filename} was paid on {paid}, more than a year before this tender closed",
        )


def _from_portal(doc: DocFacts, reader: AskingReader) -> bool:
    """Is it the tender portal's own receipt? It names the tender and the status, and shows
    the fee and the earnest money apart; a bank's statement or challan does not."""
    return (
        reader.clear(doc, "payment_status")
        and reader.clear(doc, "tender_reference")
        and any(reader.clear(doc, part) for part in PARTS.values())
    )


def _paid_in_time(doc: DocFacts, deadline: datetime, reader: AskingReader) -> tuple[bool, str]:
    raw = str(reader.value(doc, "paid_at", "Payment date and time"))
    last_day = deadline.astimezone(IST).date()
    try:
        if len(raw) == 10:  # only a date is printed
            day = date.fromisoformat(raw)
            if day != last_day:
                return day < last_day, f"{day:%d-%m-%Y}"
            raise reader.stop(
                doc, "paid_at", f"{doc.filename} shows no payment time, and it was the last day"
            )
        paid = datetime.fromisoformat(raw)
    except ValueError:
        raise reader.stop(
            doc, "paid_at", f"Payment time '{raw}' in {doc.filename} is not clear"
        ) from None
    if paid.utcoffset() is None:
        paid = paid.replace(tzinfo=IST)
    return paid <= deadline, f"{paid.astimezone(IST):%d-%m-%Y %H:%M}"


def _payment(
    criterion: Criterion,
    tender: TenderFacts,
    bid: BidFacts,
    reader: AskingReader,
    complete: bool,
) -> Outcome:
    is_emd = criterion.check == "earnest_money"
    kind = "emd_receipt" if is_emd else "tender_fee_receipt"
    expected = Decimal(str(criterion.params["required_amount"]))
    if expected == 0:
        return Outcome(ResultStatus.NOT_APPLICABLE, "This tender asks for no payment")
    custom = criterion.params.get("payment_deadline")
    deadline = datetime.fromisoformat(custom) if custom else tender.closing_at
    if deadline is None:
        raise Unclear("The tender has no payment deadline")
    allowed = is_emd and criterion.params.get("exemption_allowed") == "yes"
    exemptions = bid.of_type("emd_exemption") if allowed else []
    # A receipt sorted as the other payment counts too, if it shows this payment separately.
    part = PARTS[kind]
    payments = [
        *bid.of_type(kind),
        *(d for k in RECEIPTS if k != kind for d in bid.of_type(k) if reader.clear(d, part)),
    ]
    # A bank statement behind a portal receipt is its proof, not a second payment to judge.
    behind = {
        other.document_id
        for d in payments
        if reader.clear(d, "payment_status") and (other := _statement(d, bid, reader))
    }
    payments = [d for d in payments if d.document_id not in behind]
    if not exemptions and not payments:
        return _missing([kind, "emd_exemption"] if allowed else [kind], complete)

    details: dict[str, Any] = {
        "required_amount": str(expected),
        "deadline": deadline.isoformat(),
    }
    paid = False  # enough was paid: an exemption no longer matters
    pending: list[str] = []
    problems: list[str] = []
    for doc in payments:
        try:
            _for_this_tender(doc, deadline, reader)
            if not _payment_succeeded(doc, bid, reader):
                problems.append(f"{doc.filename}: the payment did not succeed")
                continue
            which = part if reader.clear(doc, part) else "paid_amount_inr"
            amount = reader.money(doc, which, "Paid amount")
            timed = doc
            if not reader.clear(doc, "paid_at"):
                timed = _statement(doc, bid, reader) or doc
            in_time, paid_at = _paid_in_time(timed, deadline, reader)
        except Unclear as exc:
            pending.append(str(exc))
            continue
        portal = _from_portal(doc, reader)
        # What the officer sees line by line; None: for the officer to look at
        details["conditions"] = [
            {"key": "payment", "ok": True},
            {
                "key": "amount",
                "ok": amount >= expected,
                "found": rupees(amount),
                "needed": rupees(expected),
            },
            {
                "key": "paid_by",
                "ok": True if in_time else None if portal else False,
                "found": paid_at,
                "needed": f"{deadline.astimezone(IST):%d-%m-%Y %H:%M}",
            },
        ]
        paid = paid or amount >= expected
        if amount < expected:
            problems.append(f"Found {rupees(amount)}, required {rupees(expected)}")
        elif not in_time:
            last = deadline.astimezone(IST)
            if portal:
                # The portal takes payments only while a tender is open: the payment is good,
                # the closing date on the checklist is probably not the last one.
                pending.append(
                    f"Paid {rupees(amount)} on {paid_at}, successfully and on the tender portal, "
                    f"but the closing date on the checklist is {last:%d-%m-%Y %H:%M}. The portal "
                    "takes payments only while a tender is open, so the date was probably "
                    "extended: correct it on the checklist, or pass this item"
                )
                continue
            problems.append(
                f"Paid on {paid_at}, after the deadline {last:%d-%m-%Y %H:%M}. If the closing date "
                "was extended, correct it on the checklist"
            )
        else:
            return Outcome(
                ResultStatus.MET,
                f"Paid {rupees(amount)} on {paid_at}",
                {**details, "paid_amount_inr": str(amount)},
            )
    for doc in [] if paid else exemptions:
        try:
            if reader.value(doc, "exemption_verified", "Exemption") is True:
                return Outcome(ResultStatus.MET, "The officer confirmed the exemption", details)
            problems.append(f"{doc.filename}: the exemption is not valid for this tender")
        except Unclear:
            pending.append(f"Check whether the exemption in {doc.filename} is valid")
    if pending or not complete:
        reason = "; ".join([*problems, *pending]) or "The documents are incomplete"
        return Outcome(ResultStatus.UNCLEAR, reason, details)
    return Outcome(ResultStatus.NOT_MET, "; ".join(problems), details)


def _is_similar(doc: DocFacts, definition: str | None, title: str, reader: AskingReader) -> bool:
    if reader.clear(doc, "qualifying_work"):  # the officer's answer
        return reader.value(doc, "qualifying_work", "Similar work") is True
    judged = doc.similar_work
    if (
        judged
        and judged.get("definition") == definition
        and float(judged.get("confidence", 0)) >= reader.low_confidence
    ):
        return bool(judged.get("similar"))
    raise reader.stop(doc, "qualifying_work", f"Is '{title}' similar work?")


def _experience(
    params: dict[str, Any],
    tender: TenderFacts,
    bid: BidFacts,
    reader: AskingReader,
    complete: bool,
) -> Outcome:
    certificates = bid.of_type("work_completion_certificate")
    if not certificates:
        return _missing(["work_completion_certificate"], complete)
    if tender.bid_end is None:
        raise Unclear("The tender has no closing date")
    years = params.get("similar_work_lookback_years")
    start = years_before(tender.bid_end, int(years)) if years else None
    works: dict[str, tuple[bool, Decimal, str, str]] = {}
    documents: dict[str, str] = {}
    conflicts: set[str] = set()
    pending: list[str] = []
    empty = 0  # no completion date and no value: more likely a work order than a certificate
    for doc in certificates:
        shown = [doc.fields.get(n) or {} for n in ("completion_date", "completed_value_inr")]
        if doc.read and doc.fields and all(f.get("value") in (None, "") for f in shown):
            answered = reader.clear(doc, "qualifying_work")
            if len(certificates) > 1 and not answered:
                empty += 1
                continue
        try:
            title = str(reader.value(doc, "name_of_work", "Name of work"))
            amount = reader.money(doc, "completed_value_inr", "Completed value")
            completed = reader.date(doc, "completion_date", "Completion date")
            # The same work submitted twice must count once, so each needs its reference.
            ref = str(reader.value(doc, "work_reference", "Work order number"))
            in_window = completed <= tender.bid_end and (start is None or start <= completed)
            # A work outside the window can't count, so nobody needs to judge it.
            eligible = in_window and _is_similar(
                doc, params.get("similar_work_definition"), title, reader
            )
        except Unclear as exc:
            pending.append(str(exc))
            continue
        key = " ".join(ref.casefold().split())
        work = (eligible, amount, completed.isoformat(), title)
        if key in works and works[key][:3] != work[:3]:
            conflicts.add(key)
        works[key] = work
        documents[key] = doc.document_id

    qualifying = sorted(
        (value[1] for key, value in works.items() if value[0] and key not in conflicts),
        reverse=True,
    )
    routes: list[dict[str, Any]] = []
    needed: list[str] = []
    for count, param in enumerate(
        ("one_work_percent", "two_works_percent", "three_works_percent"), 1
    ):
        if params.get(param) is not None:
            minimum = share(tender.estimated_cost, params[param])
            met = len(qualifying) >= count and qualifying[count - 1] >= minimum
            routes.append({"count": count, "minimum_per_work": str(minimum), "met": met})
            needed.append(f"{count} of at least {rupees(minimum)}")
    details: dict[str, Any] = {
        "routes": routes,
        "distinct_qualifying_works": len(qualifying),
        "qualifying_values": [str(value) for value in qualifying],
        "qualifying_documents": sorted(
            documents[key] for key, value in works.items() if value[0] and key not in conflicts
        ),
    }
    if start:
        details["window_start"] = start.isoformat()
    found = ", ".join(rupees(value) for value in qualifying) or "none"
    if any(route["met"] for route in routes):
        return Outcome(ResultStatus.MET, f"Similar works counted: {found}", details)
    if empty:
        files = "1 file shows" if empty == 1 else f"{empty} files show"
        pending.append(f"{files} no completion date and value (a work order?)")
    if conflicts or pending or not complete:
        reasons = [
            *pending,
            *(f"Certificates disagree about work {key}" for key in sorted(conflicts)),
        ]
        reason = "; ".join(reasons) or "The documents are incomplete"
        return Outcome(ResultStatus.UNCLEAR, reason, details)
    return Outcome(
        ResultStatus.NOT_MET,
        f"Similar works counted: {found}. Required: {' or '.join(needed)}",
        details,
    )


EXPERIENCE = ("verified_experience", "similar_works")
CERTIFICATES = {
    "licence_valid": "electrical_contractor_licence",
    "pwd_registration": "pwd_registration_certificate",
    "supervisor_certificate": "supervisor_competency_certificate",
}


def _check(
    criterion: Criterion, tender: TenderFacts, bid: BidFacts, complete: bool, low: float
) -> Outcome:
    reader = AskingReader(low)
    check = criterion.check
    try:
        if check is None:
            result = Outcome(ResultStatus.UNCLEAR, "Check this requirement yourself")
        elif check == "required_documents":
            result = _documents(criterion, bid, reader, complete)
        elif check in ("tender_fee", "earnest_money"):
            result = _payment(criterion, tender, bid, reader, complete)
        elif check in ("verified_experience", "similar_works"):
            result = _experience(criterion.params, tender, bid, reader, complete)
        elif missing := [k for k in criterion.evidence_doc_types if not bid.of_type(k)]:
            result = _missing(missing, complete)
        elif check in RULES:
            result = RULES[check](criterion.params, tender, bid, reader)
        else:
            result = Outcome(ResultStatus.UNCLEAR, f"No rule for check '{check}'")
    except Unclear as exc:
        result = Outcome(ResultStatus.UNCLEAR, str(exc))
    result.evidence = reader.evidence
    if result.status is ResultStatus.UNCLEAR and reader.questions:
        result.details = {**result.details, "questions": reader.questions}
    return result


OWNED = {"licence_valid", "pwd_registration", "gst_registration", *EXPERIENCE}


def _whose(outcome: Outcome, bid: BidFacts, low: float) -> Outcome:
    """A good document of another company is not a pass: the officer looks at the name."""
    used = {e["document_id"] for e in outcome.evidence}
    docs = [d for d in bid.documents if d.document_id in used]
    names = {d.filename: name for d in docs if (name := other_firm(d, bid, low))}
    if outcome.details.get("qualifying_documents"):
        counted = set(outcome.details["qualifying_documents"])
        names = {
            d.filename: names[d.filename]
            for d in docs
            if d.document_id in counted and d.filename in names
        }
    if not names:
        return outcome
    listing = "; ".join(f"{file} is in the name of '{name}'" for file, name in names.items())
    return Outcome(
        ResultStatus.UNCLEAR,
        f"{listing}, but the bidder is '{bid.company_name}'. Otherwise: {outcome.reason}",
        outcome.details,
        outcome.evidence,
    )


def _own_works(
    outcome: Outcome,
    criterion: Criterion,
    tender: TenderFacts,
    bid: BidFacts,
    complete: bool,
    low: float,
) -> Outcome:
    """If the works in the bidder's own name are enough by themselves, a certificate of another
    company among the papers changes nothing: it is left out, and the reason says so."""
    others = [(d, name) for d in bid.documents if (name := other_firm(d, bid, low))]
    left = {d.document_id for d, _ in others}
    own = [d for d in bid.documents if d.document_id not in left]
    again = _verify(criterion, tender, replace(bid, documents=own), complete, low)
    if again.status is not ResultStatus.MET:
        return outcome
    counted = set(outcome.details.get("qualifying_documents", []))
    left_out = "; ".join(
        f"{d.filename} ('{name}')" for d, name in others if d.document_id in counted
    )
    if left_out:
        again.reason += f". Not counted, in the name of another company: {left_out}"
    return again


# Papers that a partner, a maker or a dealer gives: another company's name on them is right.
PARTNER_PAPER = re.compile(
    r"\bmou\b|memorandum of understanding|consent|\boem\b|\bmaf\b|manufacturer|dealer|distributor|"
    r"authori[sz]ation (?:form|letter)|sub-?\s?contractor|(?:civil|electrical) contractor'?s?\b",
    re.IGNORECASE,
)
# What only the tender portal or the office can show: it is never among the uploaded papers.
NOT_IN_FILES = re.compile(
    r"digital signature|\bdsc\b|hard copy|sealed (?:envelope|cover)|"
    r"(?:regist|enrol|enlist)\w*.{0,60}(?:portal|mahatenders|website|e-?tender)",
    re.IGNORECASE,
)
# Conditions that no paper of the bidder can prove, or that ask for a statement only if there is
# something to state. Finding nothing about them is not a failure.
NOTHING_TO_SHOW = re.compile(
    r"\bmust not (?:be|have)\b|\bshall not (?:be|have)\b|ineligib|"
    r"\bdisclos|\bif (?:any|applicable|sub-?\s?contract|the bidder|civil)|^if\b|"
    r"\binformation (?:on|about|regarding) (?:any )?(?:litigation|arbitration)",
    re.IGNORECASE,
)

# A "met" whose own reason says the opposite is no pass.
SAYS_NOT_MET = re.compile(
    r"\bnot (?:clearly |fully |strictly |entirely )?(?:met|satisfied|fulfilled)\b|"
    r"\bdoes not (?:clearly |fully )?(?:meet|satisfy)\b",
    re.IGNORECASE,
)


def _with_ai(
    criterion: Criterion, base: Outcome, answer: dict[str, Any], bid: BidFacts, low: float
) -> Outcome:
    """Add what the AI found when it compared the whole file with this requirement.

    A rule's own answer is never turned into a pass by the AI. A requirement without a rule
    passes only with words that code found on the page."""
    found, reason = answer["answer"], answer["reason"]
    ai = {k: answer[k] for k in ("answer", "reason", "words", "pages")}
    details = {**base.details, "ai": ai}
    proof = [
        {
            **place,
            "field": "found_by_ai",
            "quote": answer["words"] if i == 0 else None,
            "confidence": None,
        }
        for i, place in enumerate(answer["pages"])
    ]
    no_rule = criterion.check in (None, "required_documents")
    if no_rule:
        status = {
            "met": ResultStatus.MET,
            "not_met": ResultStatus.NOT_MET,
            "doubtful": ResultStatus.UNCLEAR,
            "not_found": ResultStatus.NOT_MET,
            "not_applicable": ResultStatus.NOT_APPLICABLE,
        }[found]
        elsewhere = bool(NOT_IN_FILES.search(criterion.title))
        if found == "not_found" and elsewhere:
            status = ResultStatus.UNCLEAR
        nothing = bool(NOTHING_TO_SHOW.search(criterion.title))
        if found == "not_found" and (base.status is ResultStatus.MET or nothing):
            status = ResultStatus.UNCLEAR
        if found == "not_met":  # the paper is there: whether its flaw counts is not for the AI
            status = ResultStatus.UNCLEAR
        if criterion.check and base.status is ResultStatus.UNCLEAR and "questions" in base.details:
            status = ResultStatus.UNCLEAR  # the officer is already asked something
        partner = PARTNER_PAPER.search(criterion.title)
        stranger = None if partner else other_name(str(answer.get("company") or ""), bid, low)
        if status is ResultStatus.MET and stranger:
            status = ResultStatus.UNCLEAR
            reason = f"In the name of '{stranger}', not '{bid.company_name}'. {reason}"
        if status is ResultStatus.MET and SAYS_NOT_MET.search(reason):
            status = ResultStatus.UNCLEAR
        details["found_by_ai"] = status is ResultStatus.MET
        text = f"Not found in the bidder's files. {reason}" if found == "not_found" else reason
        if found == "not_found" and elsewhere:
            text = "The uploaded files can't show this: check it on the tender portal"
        elif found == "not_found" and nothing:
            text = f"The bidder's files say nothing about this. Decide if they have to. {reason}"
        elif found == "not_met":
            text = f"The paper is there, but the AI sees a problem: {reason}"
        return Outcome(status, text, details, [*proof, *(base.evidence if not proof else [])])

    status, text = base.status, base.reason
    if base.status is ResultStatus.MET and found == "not_met":
        status = ResultStatus.UNCLEAR
        text = f"{base.reason}. But check: {reason}"
    elif text.startswith("No file found") and proof and found != "not_found":
        status = ResultStatus.UNCLEAR
        text = f"{base.reason}. The AI saw something like it: {reason}"
    elif (
        base.status is ResultStatus.NOT_MET
        and criterion.check in EXPERIENCE
        and found in ("met", "doubtful")
        and proof
    ):
        # Which works count, and against which amount, can be worded in ways the rule does not
        # know (a share per kind of work): two different answers are for the officer.
        status = ResultStatus.UNCLEAR
        text = f"{base.reason}. But the AI reads it differently: {reason}"
    evidence = base.evidence
    if status is not ResultStatus.MET:
        evidence = [*evidence, *proof]
    return Outcome(status, text, details, evidence)


def verify(
    criterion: Criterion,
    tender: TenderFacts,
    bid: BidFacts,
    complete: bool,
    low_confidence: float = 0,
    answer: dict[str, Any] | None = None,
    all_read: bool = True,
    unanswered: bool = False,
) -> Outcome:
    """The rule's answer, with the AI's comparison (if there is one) added to it.
    `unanswered`: the AI was asked but did not answer (the connection was lost)."""
    outcome = _verify(criterion, tender, bid, complete, low_confidence)
    if outcome.status is ResultStatus.MET and criterion.check in EXPERIENCE:
        outcome = _own_works(outcome, criterion, tender, bid, complete, low_confidence)
    if outcome.status is ResultStatus.MET and criterion.check in OWNED:
        outcome = _whose(outcome, bid, low_confidence)
    if answer is None:
        missing = outcome.reason.startswith("No file found")
        if unanswered and missing and outcome.status is ResultStatus.NOT_MET:
            outcome.status = ResultStatus.UNCLEAR
            outcome.reason += ". The AI could not finish this check: run it again"
        return outcome
    result = _with_ai(criterion, outcome, answer, bid, low_confidence)
    if (
        answer["answer"] == "not_found"
        and result.status is ResultStatus.NOT_MET
        and not all_read
        and (criterion.check in (None, "required_documents"))
    ):
        result.status = ResultStatus.UNCLEAR
        result.reason += " Some pages could not be read."
    return result


def _verify(
    criterion: Criterion,
    tender: TenderFacts,
    bid: BidFacts,
    complete: bool,
    low_confidence: float,
) -> Outcome:
    kind = CERTIFICATES.get(criterion.check or "")
    if kind is None:
        return _check(criterion, tender, bid, complete, low_confidence)
    certificates = bid.of_type(kind)
    if not certificates:
        return _missing([kind], complete)
    # Any one valid certificate is enough, so each is checked by itself.
    checked = [
        _check(
            criterion,
            tender,
            BidFacts(bid.company_name, bid.company_pan, [doc]),
            complete,
            low_confidence,
        )
        for doc in certificates
    ]
    return next(
        outcome
        for state in (ResultStatus.MET, ResultStatus.UNCLEAR, ResultStatus.NOT_MET)
        for outcome in checked
        if outcome.status is state
    )
