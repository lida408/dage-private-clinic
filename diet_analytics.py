#!/usr/bin/env python3
"""Transparent diet and body-trend analysis for the local scale component."""

from __future__ import annotations

import math
import re
import unicodedata
from collections import defaultdict
from datetime import date, datetime, timedelta
from statistics import mean
from typing import Any


DIET_ANALYTICS_VERSION = "diet-body-v3"
RECENT_RECORD_LIMIT = 7
RECORD_PREVIEW_MAX_CHARS = 240
_TRAINING_CLAUSE_SPLIT = re.compile(r"[\r\n。；;，,｜|]+")
_TRAINING_NON_COMPLETION_CUES = (
    "计划",
    "打算",
    "预计",
    "预定",
    "未进行",
    "没有进行",
    "没进行",
    "未训练",
    "没有训练",
    "没训练",
    "未去",
    "没有去",
    "没去",
    "未练",
    "没有练",
    "没练",
    "未完成",
    "没有完成",
    "没完成",
    "未执行",
    "没有执行",
    "没执行",
    "未继续",
    "取消",
    "跳过",
    "放弃",
    "未计入",
    "planned",
    "plan ",
    "cancelled",
    "canceled",
    "skipped",
    "did not",
)
_TRAINING_NUMBER = r"\d+(?:\.\d+)?"
_TRAINING_OBJECTIVE_VALUE = re.compile(
    rf"(?:{_TRAINING_NUMBER}\s*"
    r"(?:kg|公斤|千克|组|次|分钟|min(?:ute)?s?|小时|hours?|"
    r"km|公里|千米|米|步|bpm|千卡|kcal|大卡|秒|seconds?|%))"
    rf"|(?:RPE|RIR|心率|步数|距离|时长|用时|坡度|速度|配速|重量|负重)"
    rf"\s*[:：]?\s*{_TRAINING_NUMBER}"
    rf"|(?:{_TRAINING_NUMBER}\s*[x×*]\s*{_TRAINING_NUMBER})",
    re.IGNORECASE,
)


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


def _preview_text(value: Any, *, limit: int = RECORD_PREVIEW_MAX_CHARS) -> str | None:
    """Return a compact, single-line preview suitable for a local menu cache."""

    if value is None:
        return None
    text = " ".join(str(value).split())
    if not text:
        return None
    if len(text) <= limit:
        return text
    return text[: max(1, limit - 1)].rstrip() + "…"


def objective_training_text(value: Any) -> str | None:
    """Keep completed, measurable training clauses and discard plans or no-shows."""

    if value is None:
        return None
    normalized = unicodedata.normalize("NFKC", str(value)[:10_000])
    if not normalized.strip():
        return None
    objective_clauses: list[str] = []
    for clause in _TRAINING_CLAUSE_SPLIT.split(normalized):
        clause = clause.strip()
        if not clause:
            continue
        lowered = clause.lower()
        if any(cue.lower() in lowered for cue in _TRAINING_NON_COMPLETION_CUES):
            continue
        if not _TRAINING_OBJECTIVE_VALUE.search(clause):
            continue
        objective_clauses.append(clause)
    return _preview_text("；".join(objective_clauses))


def _record_preview(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "date": record["date"],
        "is_finalized": bool(record.get("is_finalized")),
        "meal_count": int(record.get("meal_count") or 0),
        "calories_mid_kcal": record.get("calories_mid_kcal"),
        "protein_mid_g": record.get("protein_mid_g"),
        "breakfast": _preview_text(record.get("breakfast_text")),
        "lunch": _preview_text(record.get("lunch_text")),
        "dinner": _preview_text(record.get("dinner_text")),
        "snack": _preview_text(record.get("snack_text")),
        "training": _preview_text(record.get("training_text")),
        "training_logged": bool(record.get("training_logged")),
        "sleep_logged": bool(record.get("sleep_logged")),
    }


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
    period_records = [
        record
        for record in records
        if start <= record["_day"] <= through
    ]
    numeric_window = [
        record
        for record in period_records
        if record["is_finalized"]
        and record["calories_mid_kcal"] is not None
        and record["protein_mid_g"] is not None
    ]
    activity = {
        "recorded_days": len(period_records),
        "training_days": sum(
            bool(record.get("training_logged")) for record in period_records
        ),
    }
    if not numeric_window:
        return {
            "valid_days": 0,
            "calories_mid_kcal": None,
            "protein_mid_g": None,
            "protein_g_per_kg": None,
            **activity,
        }
    protein_per_kg = [
        record["protein_g_per_kg"]
        for record in numeric_window
        if record["protein_g_per_kg"] is not None
    ]
    return {
        "valid_days": len(numeric_window),
        "calories_mid_kcal": round(
            mean(record["calories_mid_kcal"] for record in numeric_window), 1
        ),
        "protein_mid_g": round(
            mean(record["protein_mid_g"] for record in numeric_window), 1
        ),
        "protein_g_per_kg": (
            round(mean(protein_per_kg), 3) if protein_per_kg else None
        ),
        **activity,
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
        training_text = objective_training_text(source.get("training_text"))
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
                "training_text": training_text,
                "training_logged": bool(training_text),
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
    recent_records = [
        _record_preview(record)
        for record in reversed(enriched[-RECENT_RECORD_LIMIT:])
    ]
    latest_training_source = next(
        (
            record
            for record in reversed(enriched)
            if _preview_text(record.get("training_text"))
        ),
        None,
    )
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
                "breakfast": _preview_text(latest.get("breakfast_text")),
                "lunch": _preview_text(latest.get("lunch_text")),
                "dinner": _preview_text(latest.get("dinner_text")),
                "snack": _preview_text(latest.get("snack_text")),
                "training": _preview_text(latest.get("training_text")),
                "training_logged": bool(latest.get("training_logged")),
                "sleep_logged": bool(latest.get("sleep_logged")),
            }
            if latest
            else None
        ),
        "latest_training": (
            {
                "date": latest_training_source["date"],
                "training": _preview_text(
                    latest_training_source.get("training_text")
                ),
            }
            if latest_training_source
            else None
        ),
        "recent_records": recent_records,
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
