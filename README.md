# `macr-gate-48e-lite` — IRS Notice 2026-15 PFE MACR Safe Harbor & Anti-Transshipment Gate

[![CI](https://github.com/pjrpjr/macr-gate-48e-lite/actions/workflows/ci.yml/badge.svg)](https://github.com/pjrpjr/macr-gate-48e-lite/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B%20stdlib%20only-brightgreen.svg)](#3-second-quickstart)
[![Live Browser Demo](https://img.shields.io/badge/Demo-Interactive%20MACR%20Auditor-38bdf8.svg)](https://pjrpjr.github.io/macr-gate-48e-lite/)

> **Verify OBBBA §7701(a)(51) Prohibited Foreign Entity (PFE/SFE/FIE) compliance, SHA-256 locked IRS Notice 2025-08 Assigned Cost % Safe Harbor tables, and CBP 7501/MID anti-transshipment checks before the 2027-01-01 +5% MACR cliff.**
> Single-file Python 3 stdlib CLI · Zero `pip` dependencies · Fail-closed exit code `2` · 100% client-side dark-mode browser auditor (`docs/index.html`).

> **Live Interactive Browser Demo**: https://pjrpjr.github.io/macr-gate-48e-lite/

---

## Why 2027-01-01 Is a Hard All-or-Nothing Cliff for §48E / §45Y / §45X Credits

Under **OBBBA (P.L. 119-21)** and **IRS Notice 2026-15** (published 2026-02-12), falling even `0.1%` short of the statutory **Material Assistance Cost Ratio (MACR)**—or accepting a misclassified supplier controlled by a Specified Foreign Entity (SFE)—**disqualifies 100% of the clean-energy tax credit**.

| Credit & Technology Class | 2026 Floor | **2027-01-01 Cliff** | **2028-01-01 Step-Up** | Direct-Cost Basis |
|---|---:|---:|---:|---|
| **Energy Storage Technology — EST (§48E / §45Y)** | 55% | **60%** | **65%** | Direct materials + direct labor |
| **Solar / Wind Qualified Facilities (§48E / §45Y)** | 40% | **45%** | **50%** | Direct materials + direct labor |
| **Solar / Wind / Inverter Manufacturing (§45X)** | 50% | **55%** | **60%** | Direct materials ONLY |
| **Battery / Critical Mineral Manufacturing (§45X)** | 60% | **65%** | **70%** | Direct materials ONLY |

`macr-gate-48e-lite` locks the IRS Notice 2025-08 Assigned Cost % tables by SHA-256, runs exact `Decimal` MACR arithmetic across both the **Assigned Cost % Safe Harbor** and **Direct Cost Path**, enforces **OBBBA §7701(a)(51) SFE/FIE ownership/debt/IP control** limits (`>=25%` single SFE equity, `>=40%` aggregate SFE equity, `>=15%` SFE debt, or IP/governance effective control), cross-checks **CBP Form 7501 / BOL / CBP MID** origin against covered-nation transshipment corridors, and validates the statutory **penalties-of-perjury clause** and **6-year retention** rule.

---

## 3-Second Quickstart

Runs 100% offline with zero dependencies on Python 3.10+ — or open [`docs/index.html`](./docs/index.html) / [pjrpjr.github.io/macr-gate-48e-lite](https://pjrpjr.github.io/macr-gate-48e-lite/).

```bash
# 1. PASS: 2027 §48E EST Assigned-Cost Safe Harbor (67.00% >= 60.00% cliff)
python3 macr_gate_48e_lite.py --package examples/est_2027_pass.json

# 2. FAIL-CLOSED (exit code 2): 2027 EST cliff breach (56.00% < 60.00%)
python3 macr_gate_48e_lite.py --package examples/est_2027_fail_cliff.json --format json

# 3. FAIL-CLOSED (exit code 2): OBBBA FIE equity/IP control + VN/CN MID transshipment flag
python3 macr_gate_48e_lite.py --package examples/est_2027_fail_fie_transshipment.json

# 4. PASS: 2027 §45X Battery Direct-Cost Path (materials only, 68.00% >= 65.00%)
python3 macr_gate_48e_lite.py --package examples/sec45x_battery_2027_pass.json
```

Or run directly via `uvx`:

```bash
uvx --from git+https://github.com/pjrpjr/macr-gate-48e-lite macr-gate-48e-lite \
  --package examples/est_2027_pass.json
```

---

## Fail-Closed Gate Matrix & Exit Codes

| Gate | Deterministic Verification | Failure Exit Code |
|---|---|---:|
| **Statutory MACR Cliff** | Exact `Decimal` check vs 2026/2027/2028+ floor for `(section, tech, year)` | `2` |
| **Notice 2025-08 Table Lock** | SHA-256 table verification; rejects modified MPC weights or missing components | `2` |
| **§45X Labor Exclusion** | Enforces direct materials ONLY on §45X Direct-Cost Path (blocks labor padding) | `2` |
| **OBBBA §7701(a)(51) SFE/FIE** | Blocks single SFE equity `>=25%`, aggregate `>=40%`, debt `>=15%`, IP/board control, sanctions hits | `2` |
| **CBP 7501 / BOL / MID Origin** | Verifies 64-hex hashes, CBP MID 2-letter country match, and covered-nation upstream transshipment | `2` |
| **Perjury & 6-Year Retention** | Validates written `under penalties of perjury` clause, supplier EIN/TIN & `>=6` year retention | `2` |
| **Corrupt Input** | Malformed JSON or broken CSV header | `3` |

---

## Run Standalone Tests

```bash
python3 -W error::ResourceWarning -m unittest test_standalone.py -v
```

---

## Enterprise Bilateral Perjury Co-Sign & 6-Year RFC 3161 TSA Full Edition

`macr-gate-48e-lite` runs deterministic MACR and anti-transshipment verification locally. When closing **Tax Credit Insurance (TCI) binders**, **§6418 tax-credit transfers**, or **tax-equity financings**, IRS Notice 2026-15 requires verifiable supplier certifications signed under penalties of perjury and retained by both parties for **6 years**.

**MACR-Gate-48E Full Edition** adds:
- **Bilateral Dual-Key Ed25519 Co-Signing** (`supplier_perjury_officer` × `independent_ie_or_cpa` — mathematically forbids single-key self-attestation).
- **Native OpenSSL RFC 3161 TSA Anchoring** + 6-year retention metadata locked to the CBP 7501/BOL Merkle root.
- **Hash-Chained Portfolio Ledger** + 1-page offline-verifiable HTML/Markdown TCI underwriter dossiers.

👉 **[Request an Enterprise IE / CPA / TCI Workbench Pilot](https://github.com/pjrpjr/macr-gate-48e-lite/issues/new?template=b2b_enterprise_inquiry.yml)**
