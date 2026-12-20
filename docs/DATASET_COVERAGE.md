# Aarogyam — Dataset Coverage & Data Governance Report

**Last verified:** 2026-12-20

## Verified Local Dataset Totals (Gitignored)

| Metric | Verified Count | Notes |
| :--- | ---: | :--- |
| MP Administrative Districts | **55 / 55** | All official districts across 10 divisions (`app/mp_districts.py`, incl. Maihar, Mauganj, Pandhurna) |
| Facilities / Hospitals | **91** | Verified public & private listings with official source URLs |
| Verified Doctors | **20** | Official hospital-site listings with source URLs |
| Geocoded Facilities (map pins) | **23** (11 districts) | Approximate coordinates only; OpenStreetMap/Mapcarta attribution |
| Address-only Facilities | **68** | Excluded from map pins & distance sorting — coordinates never invented |
| Price Records | **76** | Strictly scoped by `use_scope` and `district` (see breakdown below) |
| Government Health Schemes | **5** | `PMJAY`, `MP_NIRAMAYAM`, `PMJAY_70`, `JSSK`, `MP_RBSK` |
| Approved Navigation Cards | **12** | EN/HI/Hinglish routing cards (`app/cards.py`) |

### Price Record Scope Breakdown (76 Total)

| `use_scope` | Count | Estimator / Optimizer Rule |
| :--- | ---: | :--- |
| `provider_scenario` | **15** | Provider-linked published tariff — eligible for same-provider totals |
| `city_scenario` | **24** | Single-publisher Bhopal range — kept separate from provider totals |
| `listing_only` | **8** | Network diagnostic listing (branch unverified) — never summed into totals |
| `reference_only` | **26** | Dated government schedules (CGHS/PM-JAY) — reference only, never deducted |
| `out_of_city_reference` | **2** | Delhi AIIMS reference — blocked from Bhopal/MP totals |
| `audit_only` | **1** | Conflicting snapshot (`BPL-1MG-PA`) — excluded for recheck |

### District Tariff Coverage vs Directory-Only

- **5 / 55 districts** carry published local tariffs or diagnostic listings: **Bhopal**, **Indore**, **Gwalior**, **Jabalpur**, and **Ujjain**.
- **50 / 55 districts** carry verified government hospital directory entries + official `.nic.in` portals with **zero** fabricated prices. Bhopal fees are strictly blocked from leaking into any other district across Estimator, Optimizer, Compare, Assistant, and Bill Analyzer.

## Public Repository & Fresh Checkout Mode (`fixtures/synthetic/`)

Because third-party local price records carry `reuse_status="permission_not_confirmed"`, raw `data/*.json`, `data/*.sqlite3*`, and `research_data/` remain strictly **gitignored**.

Fresh clones and public deployments (Docker / Railway / Render) automatically initialize SQLite from [`fixtures/synthetic/`](../fixtures/synthetic/README.md):

- **3** clearly labelled `[SYNTHETIC]` facilities
- **4** synthetic price records (`reuse_status: "synthetic_public_domain"`)
- **1** synthetic `PMJAY` placeholder scheme
- `/health` reports `"data_mode": "synthetic_demo"` and the UI displays a visible warning banner so users never mistake demo fixtures for live provider quotes.

## Attribution

- Map pin coordinates where present: © OpenStreetMap contributors (ODbL) via Mapcarta.
- Government schemes & portals: NHA (`beneficiary.nha.gov.in`), ABDM (`facility.abdm.gov.in`), MP Ayushman (`ayushmanbharat.mp.gov.in`), district `.nic.in` sites.
