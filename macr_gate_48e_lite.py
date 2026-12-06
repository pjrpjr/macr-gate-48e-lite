#!/usr/bin/env python3
"""macr-gate-48e-lite — Standalone IRS Notice 2026-15 / 2025-08 PFE MACR Safe Harbor Verifier.

100% standalone Python 3 stdlib CLI (zero pip dependencies, zero network calls).
Verifies:
  - Statutory OBBBA & IRS Notice 2026-15 MACR thresholds across 2026 / 2027 / 2028+:
      * EST (§48E/§45Y):              55% -> 60% -> 65%
      * Solar/Wind (§48E/§45Y):       40% -> 45% -> 50%
      * Solar/Wind/Inverter (§45X):   50% -> 55% -> 60%
      * Battery/Crit. Mineral (§45X): 60% -> 65% -> 70%
  - SHA-256 locked IRS Notice 2025-08 Assigned Cost Percentage Safe Harbor tables
  - Exact Decimal Direct-Cost MACR Path (material+labor for §48E/§45Y; materials ONLY for §45X)
  - OBBBA §7701(a)(51) SFE/FIE equity/debt/IP effective control & sanctions blockers
  - CBP Form 7501 / BOL / Commercial Invoice / CBP MID origin & anti-transshipment checks
  - Direct supplier written perjury clause & 6-year mandatory retention check

Exit codes:
  0 = PASS (all statutory MACR, OBBBA SFE/FIE, CBP origin & retention gates cleared)
  2 = FAIL-CLOSED (one or more statutory blockers triggered)
  3 = CORRUPT / MALFORMED INPUT

MIT License · https://github.com/pjrpjr/macr-gate-48e-lite
"""

from __future__ import annotations

import argparse
import csv
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import hashlib
import json
from pathlib import Path
import re
import sys
from typing import Any, Mapping, Sequence

SCHEMA_VERSION = "irs.2026_15.macr.v1"
CLIFF_DATE_2027 = "2027-01-01"
MANDATORY_RETENTION_YEARS = 6

_HEX64_RE = re.compile(r"^[0-9a-fA-F]{64}$")
_US_EIN_RE = re.compile(r"^\d{2}-\d{7}$")
_FOREIGN_TIN_RE = re.compile(r"^[A-Z0-9][A-Z0-9\-/]{5,24}$")
_CBP_MID_RE = re.compile(r"^[A-Z]{2}[A-Z0-9]{4,13}$")
_US_STATES = frozenset(
    {
        "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "FL", "GA",
        "HI", "ID", "IL", "IN", "IA", "KS", "KY", "LA", "ME", "MD",
        "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ",
        "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI", "SC",
        "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY", "DC",
    }
)

COVERED_NATIONS = frozenset({"CN", "RU", "KP", "IR"})
TRANSSHIPMENT_WATCH_COUNTRIES = frozenset({"VN", "MY", "TH", "KH", "ID", "LA", "MX"})

SFE_SINGLE_EQUITY_LIMIT_PCT = Decimal("25.00")
SFE_AGG_EQUITY_LIMIT_PCT = Decimal("40.00")
SFE_DEBT_LIMIT_PCT = Decimal("15.00")

STATUTORY_MACR_THRESHOLDS: dict[tuple[str, str], dict[int, Decimal]] = {
    ("48E", "EST"): {2026: Decimal("55.00"), 2027: Decimal("60.00"), 2028: Decimal("65.00"), 2029: Decimal("70.00"), 2030: Decimal("75.00")},
    ("45Y", "EST"): {2026: Decimal("55.00"), 2027: Decimal("60.00"), 2028: Decimal("65.00"), 2029: Decimal("70.00"), 2030: Decimal("75.00")},
    ("48E", "SOLAR"): {2026: Decimal("40.00"), 2027: Decimal("45.00"), 2028: Decimal("50.00"), 2029: Decimal("55.00"), 2030: Decimal("60.00")},
    ("45Y", "SOLAR"): {2026: Decimal("40.00"), 2027: Decimal("45.00"), 2028: Decimal("50.00"), 2029: Decimal("55.00"), 2030: Decimal("60.00")},
    ("48E", "WIND"): {2026: Decimal("40.00"), 2027: Decimal("45.00"), 2028: Decimal("50.00"), 2029: Decimal("55.00"), 2030: Decimal("60.00")},
    ("45Y", "WIND"): {2026: Decimal("40.00"), 2027: Decimal("45.00"), 2028: Decimal("50.00"), 2029: Decimal("55.00"), 2030: Decimal("60.00")},
    ("45X", "SOLAR"): {2026: Decimal("50.00"), 2027: Decimal("55.00"), 2028: Decimal("60.00"), 2029: Decimal("65.00"), 2030: Decimal("70.00")},
    ("45X", "WIND"): {2026: Decimal("50.00"), 2027: Decimal("55.00"), 2028: Decimal("60.00"), 2029: Decimal("65.00"), 2030: Decimal("70.00")},
    ("45X", "INVERTER"): {2026: Decimal("50.00"), 2027: Decimal("55.00"), 2028: Decimal("60.00"), 2029: Decimal("65.00"), 2030: Decimal("70.00")},
    ("45X", "BATTERY"): {2026: Decimal("60.00"), 2027: Decimal("65.00"), 2028: Decimal("70.00"), 2029: Decimal("75.00"), 2030: Decimal("80.00")},
    ("45X", "CRITICAL_MINERAL"): {2026: Decimal("60.00"), 2027: Decimal("65.00"), 2028: Decimal("70.00"), 2029: Decimal("75.00"), 2030: Decimal("80.00")},
}

NOTICE_2025_08_ASSIGNED_COST_TABLES: dict[str, dict[str, str]] = {
    "EST_GRID_SCALE": {
        "BESS_CELLS": "52.00",
        "BESS_PACK_HOUSING": "13.00",
        "BESS_THERMAL_MGMT": "6.00",
        "BESS_BMS": "4.00",
        "BESS_ENCLOSURE": "8.00",
        "BESS_INVERTER_PCS": "11.00",
        "BESS_TRANSFORMER_STRUCT": "6.00",
    },
    "SOLAR_UTILITY_TRACKER": {
        "PV_CELLS": "36.90",
        "PV_FRAME": "6.40",
        "PV_FRONT_GLASS": "5.90",
        "PV_ENCAPSULANT": "2.90",
        "PV_BACKSHEET": "2.80",
        "PV_JUNCTION_BOX": "3.20",
        "PV_INVERTER": "9.60",
        "PV_TRACKER_TORQUE_TUBE": "14.50",
        "PV_STRUCTURAL_PILES": "11.80",
        "PV_MODULE_ASSEMBLY": "6.00",
    },
    "WIND_LAND_BASED": {
        "WIND_BLADES": "23.40",
        "WIND_NACELLE_DRIVETRAIN": "47.50",
        "WIND_TOWER": "19.60",
        "WIND_FOUNDATION_FLANGE": "9.50",
    },
    "SEC45X_BATTERY_MODULE": {
        "BAT_CATHODE_ACTIVE": "38.00",
        "BAT_ANODE_GRAPHITE": "16.00",
        "BAT_ELECTROLYTE": "12.00",
        "BAT_SEPARATOR": "10.00",
        "BAT_CELL_CAN_TABS": "11.00",
        "BAT_MODULE_BMS_HARNESS": "13.00",
    },
    "SEC45X_SOLAR_INVERTER": {
        "INV_POWER_SEMIS": "34.00",
        "INV_MAGNETICS": "19.00",
        "INV_BUSBAR_CAPS": "17.00",
        "INV_CONTROL_PCB": "15.00",
        "INV_ENCLOSURE_COOLING": "15.00",
    },
}


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical_json(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _merkle_root_hex(leaves: Sequence[tuple[str, str]]) -> str:
    if not leaves:
        return _sha256_hex(b"merkle:empty")
    normalized = sorted((str(label), str(digest).lower()) for label, digest in leaves)
    level = [hashlib.sha256(f"leaf:{label}:{digest}".encode("utf-8")).digest() for label, digest in normalized]
    while len(level) > 1:
        if len(level) % 2 == 1:
            level.append(level[-1])
        level = [
            hashlib.sha256(b"node:" + level[i] + level[i + 1]).digest()
            for i in range(0, len(level), 2)
        ]
    return level[0].hex()


NOTICE_2025_08_TABLE_SHA256 = _sha256_hex(_canonical_json(NOTICE_2025_08_ASSIGNED_COST_TABLES))


def _d(val: Any, field_name: str = "value") -> Decimal:
    if isinstance(val, bool):
        raise ValueError(f"Boolean is not valid Decimal for {field_name}")
    try:
        d = Decimal(str(val).strip())
    except (InvalidOperation, ValueError, AttributeError) as exc:
        raise ValueError(f"Invalid Decimal for {field_name}: {val!r}") from exc
    if not d.is_finite():
        raise ValueError(f"Non-finite Decimal for {field_name}: {val!r}")
    return d


def _q2(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _is_hex64(val: Any) -> bool:
    return isinstance(val, str) and bool(_HEX64_RE.match(val.strip()))


def _valid_tax_id(tax_id: str, country: str) -> bool:
    tid = tax_id.strip().upper()
    if not tid:
        return False
    if country.upper() == "US":
        return bool(_US_EIN_RE.match(tid))
    return bool(_US_EIN_RE.match(tid) or _FOREIGN_TIN_RE.match(tid))


def get_statutory_min_macr_pct(credit_section: str, technology_class: str, applicable_year: int) -> Decimal:
    """Return exact IRS Notice 2026-15 statutory minimum MACR percentage."""
    sec = credit_section.strip().upper().lstrip("§")
    tech = technology_class.strip().upper()
    year_map = STATUTORY_MACR_THRESHOLDS.get((sec, tech))
    if year_map is None:
        raise ValueError(f"Unsupported (credit_section, technology_class): ({sec!r}, {tech!r})")
    if applicable_year not in year_map:
        raise ValueError(f"Unsupported applicable_year {applicable_year}; supported: {sorted(year_map)}")
    return year_map[applicable_year]


def load_mpc_items_from_csv(csv_path: Path | str) -> list[dict[str, Any]]:
    """Parse Manufactured Product Component (MPC) line items from a BOM CSV file."""
    items: list[dict[str, Any]] = []
    with open(csv_path, "r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames:
            raise ValueError("Empty MPC BOM CSV file")
        for idx, row in enumerate(reader, start=1):
            norm = {k.strip().lower(): (v.strip() if v is not None else "") for k, v in row.items() if k}
            if not any(norm.values()):
                continue

            def _bool(key: str, default: bool = False) -> bool:
                raw = norm.get(key, "")
                return default if not raw else raw.lower() in {"1", "true", "yes", "y"}

            items.append(
                {
                    "mpc_code": norm.get("mpc_code") or f"MPC_{idx}",
                    "description": norm.get("description") or norm.get("mpc_code") or f"Item {idx}",
                    "assigned_cost_pct": norm.get("assigned_cost_pct") or "0",
                    "direct_material_usd": norm.get("direct_material_usd") or "0",
                    "direct_labor_usd": norm.get("direct_labor_usd") or "0",
                    "is_pfe_claimed": _bool("is_pfe_claimed", False),
                    "supplier_name": norm.get("supplier_name", ""),
                    "supplier_country": norm.get("supplier_country", "").upper(),
                    "supplier_tax_id": norm.get("supplier_tax_id", ""),
                    "origin_country": norm.get("origin_country", "").upper(),
                    "upstream_subcomponent_origin": norm.get("upstream_subcomponent_origin", "").upper(),
                    "is_imported": _bool("is_imported", norm.get("origin_country", "").upper() != "US"),
                    "sfe_single_equity_pct": norm.get("sfe_single_equity_pct") or "0",
                    "sfe_agg_equity_pct": norm.get("sfe_agg_equity_pct") or "0",
                    "sfe_debt_pct": norm.get("sfe_debt_pct") or "0",
                    "effective_control_ip_flag": _bool("effective_control_ip_flag", False),
                    "sanctions_hit_cnt": int(norm.get("sanctions_hit_cnt") or "0"),
                    "cbp_7501_sha256": norm.get("cbp_7501_sha256", ""),
                    "bol_sha256": norm.get("bol_sha256", ""),
                    "commercial_invoice_sha256": norm.get("commercial_invoice_sha256", ""),
                    "cbp_mid": norm.get("cbp_mid", "").upper(),
                    "cbp_hq_ruling_id": norm.get("cbp_hq_ruling_id", ""),
                    "factory_state": norm.get("factory_state", "").upper(),
                }
            )
    return items


def audit_macr_package(
    package: Mapping[str, Any],
    *,
    mpc_items_override: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run deterministic fail-closed IRS Notice 2026-15 MACR, OBBBA SFE/FIE & CBP origin audit."""
    blockers: list[str] = []
    warnings: list[str] = []

    project_id = str(package.get("project_id", "")).strip() or "UNKNOWN"
    if project_id == "UNKNOWN":
        blockers.append("MISSING_PROJECT_OR_SKU_ID")

    credit_section = str(package.get("credit_section", "")).strip().upper().lstrip("§")
    tech_class = str(package.get("technology_class", "")).strip().upper()
    try:
        applicable_year = int(package.get("applicable_year", 0))
    except (TypeError, ValueError):
        applicable_year = 0

    try:
        min_macr_pct = get_statutory_min_macr_pct(credit_section, tech_class, applicable_year)
    except ValueError as exc:
        blockers.append(f"INVALID_STATUTORY_CLASSIFICATION:{exc}")
        min_macr_pct = Decimal("100.00")

    calc_method = str(package.get("calc_method", "ASSIGNED_COST_SAFE_HARBOR")).strip().upper()
    if calc_method not in {"ASSIGNED_COST_SAFE_HARBOR", "DIRECT_COST_PATH"}:
        blockers.append(f"UNSUPPORTED_CALC_METHOD:{calc_method}")

    safe_harbor_table_id = str(package.get("safe_harbor_table_id", "")).strip().upper()
    locked_table: dict[str, str] | None = None
    if calc_method == "ASSIGNED_COST_SAFE_HARBOR":
        locked_table = NOTICE_2025_08_ASSIGNED_COST_TABLES.get(safe_harbor_table_id)
        if locked_table is None:
            blockers.append(f"UNKNOWN_NOTICE_2025_08_TABLE:{safe_harbor_table_id}")
        supplied_table_hash = str(package.get("notice_2025_08_table_sha256", "")).strip().lower()
        if supplied_table_hash and supplied_table_hash != NOTICE_2025_08_TABLE_SHA256:
            blockers.append("NOTICE_2025_08_TABLE_HASH_MISMATCH")

    sanctions_snapshot_sha256 = str(package.get("sanctions_lists_snapshot_sha256", "")).strip().lower()
    if not _is_hex64(sanctions_snapshot_sha256):
        blockers.append("MISSING_OR_INVALID_SANCTIONS_SNAPSHOT_SHA256")

    supplier_cert = package.get("supplier_certification") or {}
    if not isinstance(supplier_cert, Mapping):
        supplier_cert = {}
    perjury_text = str(supplier_cert.get("perjury_declaration_text", "")).strip()
    perjury_officer = str(supplier_cert.get("officer_name", "")).strip()
    supplier_ein = str(supplier_cert.get("supplier_ein_or_tin", "")).strip()
    supplier_country = str(supplier_cert.get("supplier_country", "US")).strip().upper()
    if "under penalties of perjury" not in perjury_text.lower() or len(perjury_text) < 40:
        blockers.append("MISSING_STATUTORY_PENALTIES_OF_PERJURY_CLAUSE")
    if not perjury_officer:
        blockers.append("MISSING_SUPPLIER_PERJURY_OFFICER_NAME")
    if not _valid_tax_id(supplier_ein, supplier_country):
        blockers.append("INVALID_OR_MISSING_PRIMARY_SUPPLIER_TAX_ID")

    try:
        retention_years = int(package.get("retention_years", MANDATORY_RETENTION_YEARS))
    except (TypeError, ValueError):
        retention_years = 0
    if retention_years < MANDATORY_RETENTION_YEARS:
        blockers.append(f"RETENTION_BELOW_6YR_STATUTORY_FLOOR:got={retention_years}<{MANDATORY_RETENTION_YEARS}")
    retention_until_utc = (
        f"{applicable_year + retention_years + 1}-04-15T23:59:59Z"
        if applicable_year >= 2025 and retention_years >= 6
        else "INVALID"
    )

    raw_items = mpc_items_override if mpc_items_override is not None else package.get("mpc_items", [])
    if not isinstance(raw_items, Sequence) or isinstance(raw_items, (str, bytes)) or len(raw_items) == 0:
        blockers.append("EMPTY_MPC_BOM_LINE_ITEMS")
        raw_items = []

    seen_codes: set[str] = set()
    total_assigned = Decimal("0")
    non_pfe_assigned = Decimal("0")
    total_direct_cost = Decimal("0")
    pfe_direct_cost = Decimal("0")
    non_pfe_certified_cnt = 0
    sfe_fie_red_flags_cnt = 0
    transshipment_mid_red_flags_cnt = 0
    evidence_leaves: list[tuple[str, str]] = []
    evaluated_items: list[dict[str, Any]] = []

    for idx, item in enumerate(raw_items, start=1):
        if not isinstance(item, Mapping):
            blockers.append(f"MALFORMED_MPC_ITEM_INDEX_{idx}")
            continue
        mpc_code = str(item.get("mpc_code", "")).strip().upper() or f"ITEM_{idx}"
        if mpc_code in seen_codes:
            blockers.append(f"DUPLICATE_MPC_CODE:{mpc_code}")
        seen_codes.add(mpc_code)

        is_pfe = bool(item.get("is_pfe_claimed", False))
        item_supplier_country = str(item.get("supplier_country", "")).strip().upper()
        item_supplier_tin = str(item.get("supplier_tax_id", "")).strip()
        origin_country = str(item.get("origin_country", "")).strip().upper()
        upstream_origin = str(item.get("upstream_subcomponent_origin", "")).strip().upper()
        is_imported = bool(item.get("is_imported", origin_country != "US"))
        cbp_mid = str(item.get("cbp_mid", "")).strip().upper()
        cbp_7501_sha = str(item.get("cbp_7501_sha256", "")).strip().lower()
        bol_sha = str(item.get("bol_sha256", "")).strip().lower()
        inv_sha = str(item.get("commercial_invoice_sha256", "")).strip().lower()
        cbp_ruling = str(item.get("cbp_hq_ruling_id", "")).strip()
        factory_state = str(item.get("factory_state", "")).strip().upper()

        item_flags: list[str] = []
        assigned_pct = Decimal("0")
        direct_mat = Decimal("0")
        direct_lab = Decimal("0")

        if calc_method == "ASSIGNED_COST_SAFE_HARBOR":
            assigned_pct = _d(item.get("assigned_cost_pct", "0"), f"{mpc_code}.assigned_cost_pct")
            if locked_table is not None:
                if mpc_code not in locked_table:
                    blockers.append(f"UNLISTED_NOTICE_2025_08_MPC_CODE:{mpc_code}")
                else:
                    expected_pct = Decimal(locked_table[mpc_code])
                    if assigned_pct != expected_pct:
                        blockers.append(
                            f"ASSIGNED_COST_TABLE_TAMPER_DETECTED:{mpc_code}:"
                            f"supplied={assigned_pct}!=statutory={expected_pct}"
                        )
            total_assigned += assigned_pct
        else:
            direct_mat = _d(item.get("direct_material_usd", "0"), f"{mpc_code}.direct_material_usd")
            direct_lab = _d(item.get("direct_labor_usd", "0"), f"{mpc_code}.direct_labor_usd")
            if direct_mat < 0 or direct_lab < 0:
                blockers.append(f"NEGATIVE_DIRECT_COST:{mpc_code}")
            if credit_section == "45X":
                if bool(item.get("claim_labor_in_45x_macr", False)) and direct_lab > 0:
                    blockers.append(f"SECTION_45X_DIRECT_LABOR_FORBIDDEN_IN_MACR:{mpc_code}")
                elif direct_lab > 0:
                    warnings.append(f"SECTION_45X_LABOR_EXCLUDED_FROM_MACR:{mpc_code}")
                eligible_cost = direct_mat
            else:
                eligible_cost = direct_mat + direct_lab
            total_direct_cost += eligible_cost

        if not is_pfe:
            single_eq = _d(item.get("sfe_single_equity_pct", "0"), f"{mpc_code}.sfe_single_equity_pct")
            agg_eq = _d(item.get("sfe_agg_equity_pct", "0"), f"{mpc_code}.sfe_agg_equity_pct")
            debt_pct = _d(item.get("sfe_debt_pct", "0"), f"{mpc_code}.sfe_debt_pct")
            eff_ctrl = bool(item.get("effective_control_ip_flag", False)) or bool(
                item.get("sfe_board_appointment_right", False)
            )
            sanctions_hits = int(item.get("sanctions_hit_cnt", 0))

            if not _valid_tax_id(item_supplier_tin, item_supplier_country or origin_country):
                flag = f"MISSING_OR_INVALID_SUPPLIER_TAX_ID:{mpc_code}"
                item_flags.append(flag)
                blockers.append(flag)
            if item_supplier_country in COVERED_NATIONS or origin_country in COVERED_NATIONS:
                flag = f"COVERED_NATION_OR_SFE_CLAIMED_NON_PFE:{mpc_code}"
                item_flags.append(flag)
                blockers.append(flag)
                sfe_fie_red_flags_cnt += 1
            if single_eq >= SFE_SINGLE_EQUITY_LIMIT_PCT:
                flag = f"OBBBA_FIE_SINGLE_SFE_EQUITY_GE_25PCT:{mpc_code}:{single_eq}%"
                item_flags.append(flag)
                blockers.append(flag)
                sfe_fie_red_flags_cnt += 1
            if agg_eq >= SFE_AGG_EQUITY_LIMIT_PCT:
                flag = f"OBBBA_FIE_AGGREGATE_SFE_EQUITY_GE_40PCT:{mpc_code}:{agg_eq}%"
                item_flags.append(flag)
                blockers.append(flag)
                sfe_fie_red_flags_cnt += 1
            if debt_pct >= SFE_DEBT_LIMIT_PCT:
                flag = f"OBBBA_FIE_SFE_DEBT_GE_15PCT:{mpc_code}:{debt_pct}%"
                item_flags.append(flag)
                blockers.append(flag)
                sfe_fie_red_flags_cnt += 1
            if eff_ctrl:
                flag = f"OBBBA_FIE_EFFECTIVE_CONTROL_IP_OR_GOVERNANCE:{mpc_code}"
                item_flags.append(flag)
                blockers.append(flag)
                sfe_fie_red_flags_cnt += 1
            if sanctions_hits > 0:
                flag = f"SANCTIONS_OR_UFLPA_ENTITY_HIT:{mpc_code}:hits={sanctions_hits}"
                item_flags.append(flag)
                blockers.append(flag)
                sfe_fie_red_flags_cnt += 1
            if not _is_hex64(inv_sha):
                flag = f"MISSING_COMMERCIAL_INVOICE_SHA256:{mpc_code}"
                item_flags.append(flag)
                blockers.append(flag)

            if is_imported:
                if not _is_hex64(cbp_7501_sha):
                    flag = f"MISSING_CBP_7501_SHA256:{mpc_code}"
                    item_flags.append(flag)
                    blockers.append(flag)
                if not _is_hex64(bol_sha):
                    flag = f"MISSING_BOL_SHA256:{mpc_code}"
                    item_flags.append(flag)
                    blockers.append(flag)
                if not _CBP_MID_RE.match(cbp_mid):
                    flag = f"INVALID_OR_MISSING_CBP_MID:{mpc_code}"
                    item_flags.append(flag)
                    blockers.append(flag)
                    transshipment_mid_red_flags_cnt += 1
                else:
                    if cbp_mid[:2] != origin_country:
                        flag = f"CBP_MID_COUNTRY_MISMATCH_TRANSSHIPMENT_FLAG:{mpc_code}:mid={cbp_mid[:2]}!=origin={origin_country}"
                        item_flags.append(flag)
                        blockers.append(flag)
                        transshipment_mid_red_flags_cnt += 1
                    if cbp_mid[:2] in COVERED_NATIONS:
                        flag = f"CBP_MID_COVERED_NATION_ORIGIN:{mpc_code}:mid={cbp_mid}"
                        item_flags.append(flag)
                        blockers.append(flag)
                        transshipment_mid_red_flags_cnt += 1
                if origin_country in TRANSSHIPMENT_WATCH_COUNTRIES and upstream_origin in COVERED_NATIONS and not cbp_ruling:
                    flag = f"TRANSSHIPMENT_COVERED_NATION_UPSTREAM_FLAG:{mpc_code}:{upstream_origin}->{origin_country}"
                    item_flags.append(flag)
                    blockers.append(flag)
                    transshipment_mid_red_flags_cnt += 1
            else:
                if origin_country != "US" or factory_state not in _US_STATES:
                    flag = f"INVALID_US_DOMESTIC_FACTORY_LOCATION:{mpc_code}"
                    item_flags.append(flag)
                    blockers.append(flag)

            if not item_flags:
                non_pfe_certified_cnt += 1
                if calc_method == "ASSIGNED_COST_SAFE_HARBOR":
                    non_pfe_assigned += assigned_pct
            elif calc_method == "DIRECT_COST_PATH":
                pfe_direct_cost += eligible_cost
        elif calc_method == "DIRECT_COST_PATH":
            pfe_direct_cost += eligible_cost

        evidence_leaves.append(
            (mpc_code, _sha256_hex(f"{mpc_code}|{origin_country}|{cbp_mid}|{cbp_7501_sha}|{bol_sha}|{inv_sha}".encode("utf-8")))
        )
        evaluated_items.append(
            {
                "mpc_code": mpc_code,
                "is_pfe_claimed": is_pfe,
                "origin_country": origin_country,
                "cbp_mid": cbp_mid or "US-DOMESTIC",
                "assigned_cost_pct": str(_q2(assigned_pct)),
                "flags": item_flags,
            }
        )

    if calc_method == "ASSIGNED_COST_SAFE_HARBOR" and locked_table is not None:
        missing_mpcs = sorted(set(locked_table.keys()) - seen_codes)
        if missing_mpcs:
            blockers.append(f"INCOMPLETE_NOTICE_2025_08_BOM_MISSING_MPCS:{','.join(missing_mpcs)}")
        if total_assigned != Decimal("100.00"):
            blockers.append(f"ASSIGNED_COST_TOTAL_NOT_100PCT:sum={_q2(total_assigned)}")

    if calc_method == "ASSIGNED_COST_SAFE_HARBOR":
        computed_macr_pct = _q2((non_pfe_assigned / total_assigned) * Decimal("100")) if total_assigned > 0 else Decimal("0.00")
    else:
        computed_macr_pct = _q2(((total_direct_cost - pfe_direct_cost) / total_direct_cost) * Decimal("100")) if total_direct_cost > 0 else Decimal("0.00")

    margin = _q2(computed_macr_pct - min_macr_pct)
    if computed_macr_pct < min_macr_pct:
        blockers.append(f"MACR_BELOW_STATUTORY_THRESHOLD:{computed_macr_pct}%<{min_macr_pct}%")

    macr_pass = len(blockers) == 0 and computed_macr_pct >= min_macr_pct
    return {
        "schema_version": SCHEMA_VERSION,
        "project_id": project_id,
        "credit_section": credit_section,
        "technology_class": tech_class,
        "applicable_year": applicable_year,
        "calc_method": calc_method,
        "statutory_min_macr_pct": str(_q2(min_macr_pct)),
        "computed_macr_pct": str(computed_macr_pct),
        "margin_above_cliff_pct": str(margin),
        "macr_pass": macr_pass,
        "verdict": "PASS_MACR_SAFE_HARBOR" if macr_pass else "HOLD_MACR_FAIL_CLOSED",
        "exit_code": 0 if macr_pass else 2,
        "notice_2025_08_table_sha256": NOTICE_2025_08_TABLE_SHA256,
        "external_cbp_and_invoice_merkle_root": _merkle_root_hex(evidence_leaves),
        "non_pfe_certified_cnt": non_pfe_certified_cnt,
        "mpc_line_items_cnt": len(evaluated_items),
        "sfe_fie_control_red_flags_cnt": sfe_fie_red_flags_cnt,
        "transshipment_mid_red_flags_cnt": transshipment_mid_red_flags_cnt,
        "retention_years": retention_years,
        "retention_until_utc": retention_until_utc,
        "blockers": blockers,
        "warnings": warnings,
        "evaluated_items": evaluated_items,
    }


def _cli(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="macr-gate-48e-lite: Zero-dep IRS Notice 2026-15 PFE MACR Safe Harbor & Anti-Transshipment Gate"
    )
    parser.add_argument("--package", required=True, type=Path, help="Input MACR JSON package path")
    parser.add_argument("--bom-csv", type=Path, help="Optional MPC BOM CSV overriding package.mpc_items")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args(argv)

    try:
        pkg = json.loads(args.package.read_text(encoding="utf-8"))
        mpc_override = load_mpc_items_from_csv(args.bom_csv) if args.bom_csv else None
        report = audit_macr_package(pkg, mpc_items_override=mpc_override)
    except Exception as exc:
        print(f"ERROR: malformed input: {exc}", file=sys.stderr)
        return 3

    if args.format == "json":
        print(json.dumps(report, indent=2))
    else:
        print(
            f"[{report['verdict']}] {report['credit_section']} {report['technology_class']} "
            f"{report['applicable_year']} | MACR={report['computed_macr_pct']}% "
            f"(min {report['statutory_min_macr_pct']}%, margin {report['margin_above_cliff_pct']}%) | "
            f"Retain->{report['retention_until_utc'][:10]}"
        )
        for b in report["blockers"]:
            print(f"  BLOCKER: {b}")
    return int(report["exit_code"])


if __name__ == "__main__":
    raise SystemExit(_cli())
