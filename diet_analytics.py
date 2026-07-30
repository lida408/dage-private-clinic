#!/usr/bin/env python3
"""Transparent diet and body-trend analysis for the local scale component."""

from __future__ import annotations

import math
from collections import defaultdict
from datetime import date, datetime, timedelta
from statistics import mean
from typing import Any


DIET_ANALYTICS_VERSION = "diet-body-v1"


def _number(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def _midpoint(low: Any, high: Any) -> float | None:
    values = [value for value in (_number(low), _number(high)) if value is not None]
    return mean(values) if values else None


def _day(value: Any) -> date | None:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _record_score(record: dict[str, Any]) -> float:
    nutrition_values = (
        record.get("calories_low"),
        record.get("calories_high"),
        record.get("protein_low_g"),
        record.get("protein_high_g"),
    )
    nutrition_fraction = sum(_number(value) is not None for value in nutrition_values) / 4
    meal_count = sum(
        bool(record.get(name))
        for name in ("breakfast_logged", "lunch_logged", "dinner_logged", "snack_logged")
    )
    return round(70 * nutrition_fraction + 30 * min(meal_count, 3) / 3, 2)


def select_daily_records(
    records: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Select the most complete page for each date without deleting duplicates."""

    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for source in records:
        parsed = _day(source.get("date"))
        if parsed is None:
            continue
        record = dict(source)
        record["date"] = parsed.isoformat()
        record["_selection_score"] = _record_score(record)
        grouped[record["date"]].append(record)

    selected: list[dict[str, Any]] = []
    duplicate_counts: dict[str, int] = {}
    for day_value, candidates in grouped.items():
        candidates.sort(
            key=lambda item: (
                float(item.get("_selection_score") or 0),
                str(item.get("last_edited_time") or ""),
                str(item.get("page_id") or ""),
            )
        )
        winner = dict(candidates[-1])
        winner["duplicate_count"] = max(0, len(candidates) - 1)
        selected.append(winner)
        if len(candidates) > 1:
            duplicate_counts[day_value] = len(candidates) - 1
    selected.sort(key=lambda item: item["date"])
    return selected, duplicate_counts


def _pearson(pairs: list[tuple[float, float]]) -> float | None:
    if len(pairs) < 2:
        return None
    xs = [pair[0] for pair in pairs]
    ys = [pair[1] for pair in pairs]
    x_mean = mean(xs)
    y_mean = mean(ys)
    numerator = sum((x - x_mean) * (y - y_mean) for x, y in pairs)
    x_scale = math.sqrt(sum((x - x_mean) ** 2 for x in xs))
    y_scale = math.sqrt(sum((y - y_mean) ** 2 for y in ys))
    if x_scale <= 1e-12 or y_scale <= 1e-12:
        return None
    return round(numerator / (x_scale * y_scale), 4)


def _rolling(
    records: list[dict[str, Any]],
    through: date,
    window_days: int,
) -> dict[str, Any]:
    start = through - timedelta(days=window_days - 1)
    window = [
        record
        for record in records
        if record["is_finalized"]
        and start <= record["_day"] <= through
        and record["calories_mid_kcal"] is not None
        and record["protein_mid_g"] is not None
    ]
    if not window:
        return {
            "valid_days": 0,
            "calories_mid_kcal": None,
            "protein_mid_g": None,
            "protein_g_per_kg": None,
        }
    protein_per_kg = [
        record["protein_g_per_kg"]
        for record in window
        if record["protein_g_per_kg"] is not None
    ]
    return {
        "valid_days": len(window),
        "calories_mid_kcal": round(
            mean(record["calories_mid_kcal"] for record in window), 1
        ),
        "protein_mid_g": round(mean(record["protein_mid_g"] for record in window), 1),
        "protein_g_per_kg": (
            round(mean(protein_per_kg), 3) if protein_per_kg else None
        ),
    }


def _baseline_status(day_count: int) -> str:
    if day_count < 7:
        return "建立饮食基线"
    if day_count < 14:
        return "短期饮食基线可用"
    return "个人饮食基线可用"


def analyze_diet_and_body(
    records: list[dict[str, Any]],
    body_days: list[dict[str, Any]],
    *,
    fallback_weight_kg: float | None = None,
    today: date | None = None,
) -> dict[str, Any]:
    """Build conservative rolling diet signals and lagged body correlations."""

    today = today or datetime.now().astimezone().date()
    selected, duplicates = select_daily_records(records)
    body_by_date = {
        str(item["date"])[:10]: item for item in body_days if _day(item.get("date"))
    }

    enriched: list[dict[str, Any]] = []
    for source in selected:
        parsed_day = _day(source["date"])
        assert parsed_day is not None
        calories_mid = _midpoint(
            source.get("calories_low"), source.get("calories_high")
        )
        protein_mid = _midpoint(
            source.get("protein_low_g"), source.get("protein_high_g")
        )
        body = body_by_date.get(source["date"]) or {}
        weight = (
            _number(source.get("weight_kg"))
            or _number(body.get("weight_kg"))
            or _number(fallback_weight_kg)
        )
        meal_count = sum(
            bool(source.get(name))
            for name in (
                "breakfast_logged",
                "lunch_logged",
                "dinner_logged",
                "snack_logged",
            )
        )
        is_finalized = parsed_day < today or bool(source.get("dinner_logged"))
        enriched.append(
            {
                **source,
                "_day": parsed_day,
                "calories_mid_kcal": (
                    round(calories_mid, 1) if calories_mid is not None else None
                ),
                "protein_mid_g": (
                    round(protein_mid, 1) if protein_mid is not None else None
                ),
                "protein_g_per_kg": (
                    round(protein_mid / weight, 3)
                    if protein_mid is not None and weight and weight > 0
                    else None
                ),
                "meal_count": meal_count,
                "record_completeness": _record_score(source),
                "is_finalized": is_finalized,
            }
        )

    finalized_numeric = [
        record
        for record in enriched
        if record["is_finalized"]
        and record["calories_mid_kcal"] is not None
        and record["protein_mid_g"] is not None
    ]
    finalized_count = len(finalized_numeric)

    body_dates = sorted(
        parsed
        for parsed in (_day(item.get("date")) for item in body_days)
        if parsed is not None
    )
    paired_dates = sorted(
        record["_day"] for record in finalized_numeric if record["date"] in body_by_date
    )
    diet_by_date = {record["_day"]: record for record in finalized_numeric}
    body_by_day = {
        parsed: body_by_date[parsed.isoformat()]
        for parsed in body_dates
        if parsed.isoformat() in body_by_date
    }
    calorie_weight_pairs: list[tuple[float, float]] = []
    protein_ffm_pairs: list[tuple[float, float]] = []
    for current_day in body_dates:
        prior_day = current_day - timedelta(days=1)
        if prior_day not in diet_by_date or prior_day not in body_by_day:
            continue
        current_body = body_by_day[current_day]
        prior_body = body_by_day[prior_day]
        current_weight = _number(current_body.get("weight_kg"))
        prior_weight = _number(prior_body.get("weight_kg"))
        if current_weight is not None and prior_weight is not None:
            calorie_weight_pairs.append(
                (
                    float(diet_by_date[prior_day]["calories_mid_kcal"]),
                    current_weight - prior_weight,
                )
            )
        current_ffm = _number(current_body.get("fat_free_mass_kg"))
        prior_ffm = _number(prior_body.get("fat_free_mass_kg"))
        protein_per_kg = diet_by_date[prior_day].get("protein_g_per_kg")
        if (
            protein_per_kg is not None
            and current_ffm is not None
            and prior_ffm is not None
        ):
            protein_ffm_pairs.append(
                (float(protein_per_kg), current_ffm - prior_ffm)
            )

    calorie_correlation = (
        _pearson(calorie_weight_pairs) if len(calorie_weight_pairs) >= 14 else None
    )
    protein_correlation = (
        _pearson(protein_ffm_pairs) if len(protein_ffm_pairs) >= 14 else None
    )
    if len(calorie_weight_pairs) < 14:
        joint_status = "建立饮食-身体联合基线"
        explanation = (
            f"已有 {len(calorie_weight_pairs)} 组前日饮食—次日身体配对，"
            "至少需要 14 组才显示相关性"
        )
    else:
        signals: list[str] = []
        if calorie_correlation is None or abs(calorie_correlation) < 0.25:
            signals.append("前日热量与次晨体重变化暂无稳定线性关系")
        else:
            direction = "同向" if calorie_correlation > 0 else "反向"
            signals.append(
                f"前日热量与次晨体重变化呈{direction}相关 "
                f"(r={calorie_correlation:+.2f})"
            )
        if protein_correlation is not None:
            if abs(protein_correlation) < 0.25:
                signals.append("蛋白质密度与次日去脂体重变化暂无稳定线性关系")
            else:
                direction = "同向" if protein_correlation > 0 else "反向"
                signals.append(
                    f"蛋白质密度与次日去脂体重变化呈{direction}相关 "
                    f"(r={protein_correlation:+.2f})"
                )
        joint_status = "饮食-身体相关性可观察"
        explanation = "；".join(signals)

    daily_results: list[dict[str, Any]] = []
    valid_so_far = 0
    paired_so_far = 0
    for record in enriched:
        if (
            record["is_finalized"]
            and record["calories_mid_kcal"] is not None
            and record["protein_mid_g"] is not None
        ):
            valid_so_far += 1
        if record["_day"] in paired_dates:
            paired_so_far += 1
        rolling_7 = _rolling(enriched, record["_day"], 7)
        daily_results.append(
            {
                "date": record["date"],
                "page_id": record.get("page_id"),
                "page_url": record.get("page_url"),
                "duplicate_count": record.get("duplicate_count", 0),
                "is_finalized": record["is_finalized"],
                "record_completeness": record["record_completeness"],
                "meal_count": record["meal_count"],
                "calories_mid_kcal": record["calories_mid_kcal"],
                "protein_mid_g": record["protein_mid_g"],
                "protein_g_per_kg": record["protein_g_per_kg"],
                "rolling_7": rolling_7,
                "baseline_status": _baseline_status(valid_so_far),
                "paired_day_count": paired_so_far,
                "joint_status": (
                    joint_status
                    if record is enriched[-1]
                    else "联合样本积累中"
                ),
            }
        )

    latest = enriched[-1] if enriched else None
    through = latest["_day"] if latest else today
    rolling_7 = _rolling(enriched, through, 7)
    rolling_14 = _rolling(enriched, through, 14)
    notes: list[str] = []
    if latest and not latest["is_finalized"]:
        notes.append("今日饮食记录尚未完成，当前数值不进入滚动均值")
    if duplicates:
        notes.append(
            f"{len(duplicates)} 个日期存在重复页面；已选择字段最完整页面，未删除原页面"
        )
    return {
        "version": DIET_ANALYTICS_VERSION,
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "record_count": len(records),
        "day_count": len(enriched),
        "finalized_day_count": finalized_count,
        "duplicate_page_count": sum(duplicates.values()),
        "duplicate_dates": sorted(duplicates),
        "baseline_status": _baseline_status(finalized_count),
        "latest": (
            {
                "date": latest["date"],
                "is_finalized": latest["is_finalized"],
                "record_completeness": latest["record_completeness"],
                "meal_count": latest["meal_count"],
                "calories_low": _number(latest.get("calories_low")),
                "calories_high": _number(latest.get("calories_high")),
                "calories_mid_kcal": latest["calories_mid_kcal"],
                "protein_low_g": _number(latest.get("protein_low_g")),
                "protein_high_g": _number(latest.get("protein_high_g")),
                "protein_mid_g": latest["protein_mid_g"],
                "protein_g_per_kg": latest["protein_g_per_kg"],
                "training_logged": bool(latest.get("training_logged")),
                "sleep_logged": bool(latest.get("sleep_logged")),
            }
            if latest
            else None
        ),
        "rolling": {
            "seven_day": rolling_7,
            "fourteen_day": rolling_14,
        },
        "body_pairing": {
            "same_day_count": len(paired_dates),
            "lag_pair_count": len(calorie_weight_pairs),
            "status": joint_status,
            "calorie_to_next_weight_correlation": calorie_correlation,
            "protein_to_next_ffm_correlation": protein_correlation,
            "explanation": explanation,
        },
        "daily": daily_results,
        "notes": notes,
        "disclaimer": (
            "饮食热量和蛋白质来自记录中的估算区间；相关性不代表因果，"
            "也不用于诊断或自动调整饮食处方。"
        ),
    }
