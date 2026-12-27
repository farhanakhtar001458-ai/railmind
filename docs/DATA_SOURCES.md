# RailMind — Data Sources & Synthetic Assumptions

**IMPORTANT:** RailMind is a research simulator. **No live Indian Railways API feed is used**, and **no synthetic schedule is presented as an official Indian Railways timetable.**

## 1. Publicly Verified Geographic & Corridor Facts

| Fact | Value | Source | Verification Status |
|---|---|---|---|
| Zone & Divisions | West Central Railway (WCR): Bhopal Division & Jabalpur Division | Wikipedia (`Bhopal_railway_division`, `Jabalpur_Junction_railway_station`, `Itarsi`) | Verified |
| Track Gauge & Traction | 1,676 mm Broad Gauge, 25 kV AC Electrified | Wikipedia (`Bhopal–Nagpur_section`, `Coimbatore–Jabalpur_Weekly_Superfast_Express`) | Verified |
| Operating Speed (Group A) | Up to 130 km/h on upgraded Bhopal–Itarsi stretches (160 km/h corridor class) | Wikipedia (`Bhopal–Nagpur_section`, `Rani_Kamalapati–Hazrat_Nizamuddin_Vande_Bharat_Express`) | Verified |
| Bhopal Jn (BPL) coords | `23.2672° N, 77.4130° E`, ch. `843.325 km` | Wikipedia & WCR EPC Bridge Schedule (`Kalhar-Itarsi 4th line`) | Verified |
| Rani Kamalapati (RKMP) coords | `23.2216° N, 77.4401° E`, ch. `837.100 km` | Wikipedia (`Rani_Kamalapati_railway_station`) & WCR schedule | Verified |
| Bhopal–Itarsi station order | BPL → RKMP → MSO → MDDP → ODG → BKA → MDG → BNI → NDPM → PRKD → ET (~98.2 km chainage) | WCR EPC Bridge Schedule (`DYCE-C-1-BPL-01-2026`) | Verified |
| Itarsi Jn (ET) coords | `22.6081° N, 77.7669° E`, ch. `745.130 km` | Wikipedia (`Itarsi_Junction_railway_station`) | Verified |
| Jabalpur Jn (JBP) coords | `23.1647° N, 79.9511° E` | Wikipedia (`Jabalpur_Junction_railway_station`) | Verified |
| Itarsi–Jabalpur station order | ET → BGTA → GMD → SGP → SXF → PPI → BKH → SCKR → GAR → BNE → KY → NU → GPC → BELD → SRID → MML → JBP (~245–254 km) | Public route summaries (`22188 Intercity Exp` / `Vindhyachal Exp` / `eRail` / `ConfirmTkt`) | Verified sequence |
| Signalling concept | 4-aspect colour-light MACL, Absolute vs. Automatic Block, 120 m overlap, fail-safe red | SATHEE IIT Kanpur & PIB Press Release (`PRID=1988781`) | Conceptual reference only |

## 2. Clearly Labelled Synthetic Dataset (`corridor_bij_v1`, default `seed=42`)

All operational datasets stored under `backend/app/data/` are **synthetically generated** and tagged with `data_origin = "synthetic_research_v1"`:

- **Selected 21 stations** along the Bhopal–Itarsi–Jabalpur corridor (11 on Bhopal–Itarsi incl. BPL, RKMP, MSO, MDDP, ODG, BKA, MDG, BNI, NDPM, PRKD, ET; 10 key stations on Itarsi–Jabalpur incl. BGTA, SGP, PPI, BKH, GAR, KY, NU, SRID, MML, JBP), **plus 1 synthetic bypass loop edge** (`RKMP–BNI-BYPASS` clearly flagged `is_synthetic_topology: true` ONLY for research rerouting experiments? Actually better: keep the real corridor double/triple-track main line + **passing loop / freight yard siding at Itarsi (`ET-LOOP`) & Barkhera (`BKA-LOOP`) & Pipariya (`PPI-LOOP`)**, AND a **single clearly labelled hypothetical alternative bypass corridor (`ET-BINA-JBP` synthetic macro-bypass node `BNA-SIM`)** so rerouting algorithms can genuinely route around a blocked section without lying about MP geography! Even cleaner: use **double-track UP/DN independent track sections** on main line + **loop lines at major junctions (BPL, ET, PPI, NU, JBP)** so rerouting transfers a train to the alternate loop/bidirectional relief line with realistic capacity/speed penalty! That keeps 100% honest geography!).
- **Intermediate station coordinates** (stations other than BPL, RKMP, ET, JBP) are linearly interpolated along approximate regional corridors and marked `coord_source = "synthetic_interpolated"`.
- **Infrastructure entities:** Track sections (UP/DN + junction bypass/relief tracks), block sections (2–4 blocks per section), junctions (`BPL-JN`, `RKMP-JN`, `ET-JN`, `PPI-JN`, `GAR-JN`, `NU-JN`, `JBP-JN`), platforms (lengths 550–680 m synthetic), points/crossovers, track circuits, and abstract 4-aspect signals (`GREEN`, `DOUBLE_YELLOW`, `YELLOW`, `RED`).
- **Train services (16 synthetic trains):** Archetypes spanning Vande-style Semi-High-Speed (`SHS`), Superfast (`SF`), Express (`EXP`), Regional Passenger (`PASS`), and Freight (`FRT`). Train numbers and timetables are synthetic (`dataset_version = "bij-synth-v1.0"`).
- **Passenger demand:** Synthetic O–D boarding/alighting/transfer profiles at stations, capacity assumptions (e.g., 850–1,400 passengers), connection windows (12–25 min).
- **Disruption catalog:** 6 predefined reproducible scenarios covering Operational (late express, dwell overrun), Infrastructure (Midghat track-circuit fault, Itarsi PF closure, Pipariya maintenance block), and External (monsoon heavy rainfall speed restriction, winter dense fog).
