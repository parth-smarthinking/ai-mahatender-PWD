# Samples: test data for the PWD Electrical pilot

This folder holds the documents the backend is built and tested against.

```
samples/
├── real/                      # public documents downloaded from Mahatenders (you add these)
│   ├── nits/                  # NIT PDFs of PWD Electrical tenders
│   ├── boqs/                  # their BOQ Excel files
│   └── ssr/                   # PWD Electrical Schedule of Rates (SSR)
├── synthetic/                 # generated fake tender + fake bidders (safe to share)
│   └── PWDE-2026-001/
│       ├── tender/            # nit.pdf, boq_template.xlsx
│       └── bidders/B1..B5/    # each bidder's technical documents + financial/boq_quoted.xlsx
└── expected/                  # golden answers: what the AI must produce for each bidder
    └── PWDE-2026-001.expected.yaml
```

## Rules

- **Never put real bidder documents here.** Real bids are confidential. Only public NITs, BOQs
  and SSRs go in `real/`.
- Everything in `synthetic/` is fake and carries a "SYNTHETIC TEST DATA" watermark. Companies,
  PANs, GSTINs, licence numbers and people are invented.
- Regenerate the synthetic set at any time:

  ```bash
  backend/.venv/bin/python tools/generate_samples.py
  ```

## How to add real PWD Electrical NITs (manual, about 15 minutes)

1. Open https://mahatenders.gov.in and choose **Tenders by Organisation**.
2. Pick **Public Works Department** and look for electrical divisions
   (names usually contain "Electrical", e.g. "PWD Electrical Division, Pune").
3. Open a tender, fill in the CAPTCHA yourself, and download the NIT and the BOQ.
4. Save them as `real/nits/<tender-id>_nit.pdf` and `real/boqs/<tender-id>_boq.xlsx`.
5. Aim for 5–10 tenders with different work types: building electrification, street lighting,
   substation or transformer work, DG sets, lifts, maintenance.
6. Add one line per tender to `real/index.csv` (tender id, division, work type, estimated cost).

Do not script around the CAPTCHA; download by hand, or ask the department for the files.

## The synthetic tender: PWDE-2026-001

"Internal and external electrification of the new Sub-Divisional Office building, Nashik".
Estimated cost Rs. 1,34,54,500, completion period 12 months, bid end date 2026-12-15.

| Bidder | Designed to test | Expected result |
|---|---|---|
| B1 Suryaprakash Electricals Pvt. Ltd. | Clean bid, scanned licence | Qualified |
| B2 Ganesh Power Works | Average turnover below the limit | Disqualified (turnover) |
| B3 Vidyut Engineering Services | Licence expired before the bid end date | Disqualified (licence) |
| B4 Shree Sai Electric Contractors | Blurry scan of the work completion certificate; very low price | Clarification needed |
| B5 Om Electricals & Contractors | Bid capacity too low; similar work met through the "two works" route | Disqualified (bid capacity) |

The exact numbers and the result for every criterion are in `expected/PWDE-2026-001.expected.yaml`.
