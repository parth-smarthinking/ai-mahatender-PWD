"""Load the synthetic tender PWDE-2026-001 (step 0) into a running backend, through its API.

Creates the tender, its 5 bids, and uploads every sample file (NIT, BOQ, each bidder's
PDFs and quoted BOQ). The backend's worker then inspects each file (pages, scanned or not).
Safe to re-run: if the tender already exists it stops without changing anything.

Uses only the public API, exactly like the frontend does, so it also tests the API.

    backend/.venv/bin/python tools/load_sample_tender.py
    MT_EMAIL=... MT_PASSWORD=... backend/.venv/bin/python tools/load_sample_tender.py

Signs in as a tender officer (default: the local demo officer from frontend/.env.example).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import httpx
import yaml

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "samples" / "synthetic" / "PWDE-2026-001"
EXPECTED = ROOT / "samples" / "expected" / "PWDE-2026-001.expected.yaml"
API = os.environ.get("API_BASE_URL", "http://localhost:8000") + "/api/v1"

# Company details per bidder folder (fictional, same as tools/generate_samples.py)
COMPANIES = {
    "B1": ("Suryaprakash Electricals Pvt. Ltd.", "ZZZCS0001A"),
    "B2": ("Ganesh Power Works", "ZZZFG0002B"),
    "B3": ("Vidyut Engineering Services", "ZZZFV0003C"),
    "B4": ("Shree Sai Electric Contractors", "ZZZFS0004D"),
    "B5": ("Om Electricals & Contractors", "ZZZFO0005E"),
}


def doc_type_from(filename: str) -> str:
    """'07_work_completion_certificate_1.pdf' -> 'work_completion_certificate'."""
    stem = Path(filename).stem
    parts = stem.split("_")
    if parts[0].isdigit():
        parts = parts[1:]
    if parts and parts[-1].isdigit():
        parts = parts[:-1]
    return "_".join(parts)


def main() -> None:
    email = os.environ.get("MT_EMAIL", "officer@mahatender.local")
    password = os.environ.get("MT_PASSWORD", "Nashik-Officer-7421")
    expected = yaml.safe_load(EXPECTED.read_text())["tender"]

    with httpx.Client(base_url=API, timeout=60) as api:
        r = api.post("/auth/login", data={"username": email, "password": password})
        r.raise_for_status()
        api.headers["Authorization"] = f"Bearer {r.json()['access_token']}"

        existing = [t for t in api.get("/tenders").json() if t["reference_no"] == expected["id"]]
        if existing:
            print(f"{expected['id']} already loaded (id {existing[0]['id']}). Nothing to do.")
            return

        tender = api.post(
            "/tenders",
            json={
                "reference_no": expected["id"],
                "title": expected["name_of_work"],
                "work_category": expected["work_category"],
                "estimated_cost": str(expected["estimated_cost"]),
                "emd_amount": str(expected["emd"]),
                "completion_months": expected["completion_months"],
                "bid_submission_end": f"{expected['bid_end_date']}T17:00:00+05:30",
            },
        )
        tender.raise_for_status()
        tid = tender.json()["id"]
        print(f"tender {expected['id']} created: {tid}")

        def upload(path: Path, url: str, doc_type: str) -> None:
            with path.open("rb") as fh:
                res = api.post(url, files={"file": (path.name, fh)}, data={"doc_type": doc_type})
            res.raise_for_status()
            print(f"  uploaded {path.name} ({doc_type})")

        upload(SAMPLE / "tender" / "nit.pdf", f"/tenders/{tid}/documents", "nit")
        upload(SAMPLE / "tender" / "boq_template.xlsx", f"/tenders/{tid}/documents", "boq")

        for folder in sorted((SAMPLE / "bidders").iterdir()):
            code = folder.name.split("_")[0]
            name, pan = COMPANIES[code]
            bid = api.post(
                f"/tenders/{tid}/bids",
                json={
                    "company": {"name": name, "pan": pan, "gstin": f"27{pan}1Z5"},
                    "submitted_at": "2026-12-14T16:30:00+05:30",
                },
            )
            bid.raise_for_status()
            bid_id = bid.json()["id"]
            print(f"bid {code} {name}: {bid_id}")
            for pdf in sorted(folder.glob("*.pdf")):
                upload(pdf, f"/tenders/{tid}/bids/{bid_id}/documents", doc_type_from(pdf.name))
            upload(folder / "financial" / "boq_quoted.xlsx", f"/tenders/{tid}/bids/{bid_id}/documents", "boq_quoted")

    print("Done. The worker is now inspecting each file in the background.")


if __name__ == "__main__":
    try:
        main()
    except httpx.HTTPStatusError as exc:
        sys.exit(f"API error {exc.response.status_code}: {exc.response.text}")
