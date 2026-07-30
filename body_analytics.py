#!/usr/bin/env python3
"""Transparent, personal trend analytics for Huawei Scale measurements.

The functions in this module deliberately separate technical measurement
quality from physiological interpretation.  They never diagnose disease and
never convert the scale's two-frequency impedance into clinical ECW/ICW
volumes.  Personal baselines are built from daily medians so repeated
measurements on one day do not create artificial confidence.
"""

from __future__ import annotations

import math
import statistics
from collections import defaultdict
from datetime import datetime
from typing import Any, Iterable


ANALYTICS_VERSION = "personal-trend-v1"
DISCLAIMER = (
    "个人趋势分析使用体重、心率和双频分段阻抗；技术质量不等于体成分绝对准确，"
    "所有水分、恢复、重组和异常提示仅用于同条件趋势观察，不作医疗诊断。"
)


def _number(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _rounded(value: float | None, digits: int = 4) -> float | None:
    return round(value, digits) if value is not None and math.isfinite(value) else None


def _median(values: Iterable[Any]) -> float | None:
    usable = [number for value in values if (number := _number(value)) is not None]
    return statistics.median(usable) if usable else None


def _percent_difference(left: Any, right: Any, *, signed: bool = True) -> float | None:
    left_number = _number(left)
    right_number = _number(right)
    if left_number is None or right_number is None:
        return None
    mean = (abs(left_number) + abs(right_number)) / 2.0
    if mean <= 1e-9:
        return None
    difference = (left_number - right_number) / mean * 100.0
    return difference if signed else abs(difference)


def _coefficient_of_variation(values: Iterable[Any]) -> float | None:
    usable = [number for value in values if (number := _number(value)) is not None]
    if len(usable) < 2:
        return None
    mean = statistics.fmean(usable)
    if abs(mean) <= 1e-9:
        return None
    return statistics.pstdev(usable) / abs(mean)


def _linear_slope_per_week(
    points: list[dict[str, Any]],
    key: str,
    *,
    minimum_days: int = 4,
    minimum_span_days: float = 3.0,
) -> float | None:
    pairs: list[tuple[datetime, float]] = []
    for point in points:
        value = _number(point.get(key))
        measured_at = point.get("_datetime")
        if value is not None and isinstance(measured_at, datetime):
            pairs.append((measured_at, value))
    if len(pairs) < minimum_days:
        return None
    origin = pairs[0][0]
    x_values = [(measured - origin).total_seconds() / 86400.0 for measured, _ in pairs]
    if x_values[-1] - x_values[0] < minimum_span_days:
        return None
    y_values = [value for _, value in pairs]
    x_mean = statistics.fmean(x_values)
    y_mean = statistics.fmean(y_values)
    denominator = sum((value - x_mean) ** 2 for value in x_values)
    if denominator <= 1e-12:
        return None
    slope_per_day = sum(
        (x_value - x_mean) * (y_value - y_mean)
        for x_value, y_value in zip(x_values, y_values)
    ) / denominator
    return slope_per_day * 7.0


def _robust_deviation(value: Any, baseline: Iterable[Any]) -> dict[str, float] | None:
    current = _number(value)
    usable = [number for item in baseline if (number := _number(item)) is not None]
    if current is None or len(usable) < 5:
        return None
    center = statistics.median(usable)
    absolute_deviations = [abs(item - center) for item in usable]
    mad = statistics.median(absolute_deviations)
    relative = (current - center) / center * 100.0 if abs(center) > 1e-9 else 0.0
    if mad <= max(abs(center) * 0.001, 1e-9):
        # A nearly flat baseline makes a formal robust z-score unstable.  Keep
        # a bounded relative-deviation proxy instead.
        robust_z = relative / 1.5
    else:
        robust_z = (current - center) / (1.4826 * mad)
    return {
        "baseline_median": center,
        "relative_percent": relative,
        "robust_z": max(-20.0, min(20.0, robust_z)),
    }


def _model_metrics(record: dict[str, Any]) -> dict[str, Any]:
    model = record.get("huawei_model")
    return (model.get("metrics") or {}) if isinstance(model, dict) else {}


def _model_flags(record: dict[str, Any]) -> dict[str, Any]:
    model = record.get("huawei_model")
    return (model.get("flags") or {}) if isinstance(model, dict) else {}


def _segments(record: dict[str, Any], frequency: str) -> dict[str, Any]:
    value = record.get(f"{frequency}_frequency_segments")
    return value if isinstance(value, dict) else {}


def _feature(record: dict[str, Any]) -> dict[str, Any]:
    metrics = _model_metrics(record)
    low_segments = _segments(record, "low")
    high_segments = _segments(record, "high")
    measured_at = datetime.fromisoformat(str(record["measured_at"]))
    low_whole = _number(record.get("low_whole_body_ohm"))
    high_whole = _number(record.get("high_whole_body_ohm"))
    ratio = (
        low_whole / high_whole
        if low_whole is not None and high_whole is not None and high_whole > 0
        else None
    )
    return {
        "_datetime": measured_at,
        "_date": measured_at.date().isoformat(),
        "weight_kg": _number(record.get("weight_kg")),
        "body_fat_percent": _number(
            metrics.get("body_fat_percent", record.get("scale_body_fat_percent"))
        ),
        "fat_mass_kg": _number(metrics.get("fat_mass_kg", record.get("fat_mass_kg"))),
        "fat_free_mass_kg": _number(
            metrics.get("fat_free_mass_kg", record.get("fat_free_mass_kg"))
        ),
        "skeletal_muscle_mass_kg": _number(metrics.get("skeletal_muscle_mass_kg")),
        "heart_rate_bpm": _number(record.get("heart_rate_bpm")),
        "dual_frequency_ratio": ratio,
        "low_arm_asymmetry_percent": _percent_difference(
            low_segments.get("left_arm_ohm"), low_segments.get("right_arm_ohm")
        ),
        "high_arm_asymmetry_percent": _percent_difference(
            high_segments.get("left_arm_ohm"), high_segments.get("right_arm_ohm")
        ),
        "low_leg_asymmetry_percent": _percent_difference(
            low_segments.get("left_leg_ohm"), low_segments.get("right_leg_ohm")
        ),
        "high_leg_asymmetry_percent": _percent_difference(
            high_segments.get("left_leg_ohm"), high_segments.get("right_leg_ohm")
        ),
    }


def _daily_points(features: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for feature in features:
        groups[str(feature["_date"])].append(feature)
    numeric_keys = {
        key
        for feature in features
        for key in feature
        if not key.startswith("_")
    }
    points: list[dict[str, Any]] = []
    for date_value in sorted(groups):
        group = groups[date_value]
        latest = max(item["_datetime"] for item in group)
        point: dict[str, Any] = {
            "_date": date_value,
            "_datetime": latest,
            "measurement_count": len(group),
        }
        for key in numeric_keys:
            point[key] = _median(item.get(key) for item in group)
        points.append(point)
    return points


def _data_status(day_count: int, span_days: float) -> tuple[str, str]:
    if day_count < 3:
        return "建立基线", "低"
    if day_count < 7 or span_days < 6:
        return "初步趋势", "较低"
    if day_count < 14 or span_days < 13:
        return "短期趋势可用", "中"
    return "个人趋势可用", "较高"


def _quality_analysis(
    records: list[dict[str, Any]],
    latest: dict[str, Any],
) -> dict[str, Any]:
    score = 100
    notes: list[str] = ["完整双频八电极测量已通过严格入库门槛"]
    low_raw = [
        number
        for value in latest.get("low_frequency_impedance_raw") or []
        if (number := _number(value)) is not None
    ]
    high_raw = [
        number
        for value in latest.get("high_frequency_impedance_raw") or []
        if (number := _number(value)) is not None
    ]
    if len(low_raw) != 6 or len(high_raw) != 6:
        score -= 45
        notes.append("阻抗通道不完整")
    else:
        violations = sum(1 for low, high in zip(low_raw, high_raw) if high >= low)
        if violations:
            score -= min(24, violations * 4)
            notes.append(f"{violations} 条路径的高低频关系异常")
        hand_foot_cv = max(
            _coefficient_of_variation(low_raw[2:6]) or 0.0,
            _coefficient_of_variation(high_raw[2:6]) or 0.0,
        )
        if hand_foot_cv > 0.12:
            score -= 15
            notes.append("四条手脚路径离散较大，可能存在接触差异")
        elif hand_foot_cv > 0.07:
            score -= 7
            notes.append("四条手脚路径略有离散")
        else:
            notes.append("四条手脚路径内部一致性良好")

    current_feature = _feature(latest)
    asymmetries = [
        abs(value)
        for key, value in current_feature.items()
        if key.endswith("_asymmetry_percent") and value is not None
    ]
    maximum_asymmetry = max(asymmetries, default=0.0)
    if maximum_asymmetry > 15:
        score -= 12
        notes.append("本次左右阻抗差异较大，建议同条件复测")
    elif maximum_asymmetry > 8:
        score -= 5
        notes.append("本次存在轻度左右阻抗差异")

    current_time = current_feature["_datetime"]
    previous_same_day: dict[str, Any] | None = None
    for candidate in reversed(records[:-1]):
        candidate_time = datetime.fromisoformat(str(candidate["measured_at"]))
        if candidate_time.date() != current_time.date():
            break
        if (current_time - candidate_time).total_seconds() <= 4 * 3600:
            previous_same_day = candidate
            break
    if previous_same_day:
        previous_feature = _feature(previous_same_day)
        weight_delta = abs(
            (current_feature.get("weight_kg") or 0)
            - (previous_feature.get("weight_kg") or 0)
        )
        fat_delta = abs(
            (current_feature.get("body_fat_percent") or 0)
            - (previous_feature.get("body_fat_percent") or 0)
        )
        ratio_delta = abs(
            (current_feature.get("dual_frequency_ratio") or 0)
            - (previous_feature.get("dual_frequency_ratio") or 0)
        )
        if weight_delta > 0.5:
            score -= 8
            notes.append("同日复测体重差超过 0.5 kg")
        if fat_delta > 1.5:
            score -= 8
            notes.append("同日复测模型体脂差超过 1.5 个百分点")
        if ratio_delta > 0.035:
            score -= 8
            notes.append("同日复测双频比值差异较大")
        if weight_delta <= 0.2 and fat_delta <= 0.7 and ratio_delta <= 0.015:
            notes.append("同日复测一致性良好")

    score = max(0, min(100, score))
    label = "高" if score >= 85 else "中" if score >= 70 else "低"
    return {
        "score": score,
        "label": label,
        "notes": notes,
        "physiology_limit": "技术质量高不代表体脂、肌肉和水分的绝对值达到医疗精度",
    }


def _structure_analysis(latest: dict[str, Any], height_cm: float) -> dict[str, Any]:
    metrics = _model_metrics(latest)
    weight = _number(latest.get("weight_kg"))
    fat_mass = _number(metrics.get("fat_mass_kg", latest.get("fat_mass_kg")))
    fat_free = _number(
        metrics.get("fat_free_mass_kg", latest.get("fat_free_mass_kg"))
    )
    skeletal_muscle = _number(metrics.get("skeletal_muscle_mass_kg"))
    height_m = height_cm / 100.0 if height_cm > 0 else 0.0
    height_squared = height_m * height_m if height_m > 0 else None
    limb_muscle = sum(
        value
        for key in (
            "left_arm_muscle_mass_kg",
            "right_arm_muscle_mass_kg",
            "left_leg_muscle_mass_kg",
            "right_leg_muscle_mass_kg",
        )
        if (value := _number(metrics.get(key))) is not None
    )
    limb_fat = sum(
        value
        for key in (
            "left_arm_fat_mass_kg",
            "right_arm_fat_mass_kg",
            "left_leg_fat_mass_kg",
            "right_leg_fat_mass_kg",
        )
        if (value := _number(metrics.get(key))) is not None
    )
    trunk_fat = _number(metrics.get("trunk_fat_mass_kg"))
    asmi = _number(metrics.get("skeletal_muscle_index_kg_m2"))
    if asmi is None and height_squared and limb_muscle > 0:
        asmi = limb_muscle / height_squared
    target_weights: dict[str, float] = {}
    if fat_free is not None and fat_free > 0:
        for target in (12, 15, 18):
            target_weights[str(target)] = round(fat_free / (1.0 - target / 100.0), 2)
    return {
        "fmi_kg_m2": _rounded(
            fat_mass / height_squared if fat_mass is not None and height_squared else None
        ),
        "ffmi_kg_m2": _rounded(
            fat_free / height_squared if fat_free is not None and height_squared else None
        ),
        "asmi_kg_m2": _rounded(asmi),
        "fat_to_skeletal_muscle_ratio": _rounded(
            fat_mass / skeletal_muscle
            if fat_mass is not None and skeletal_muscle and skeletal_muscle > 0
            else None
        ),
        "trunk_to_limb_fat_ratio": _rounded(
            trunk_fat / limb_fat
            if trunk_fat is not None and limb_fat > 0
            else None
        ),
        "target_weight_kg_by_body_fat_percent": target_weights,
        "target_note": "目标体重仅模拟去脂体重保持不变的数学情景，不是医学建议",
        "weight_kg": _rounded(weight),
    }


def _balance_analysis(latest: dict[str, Any]) -> dict[str, Any]:
    metrics = _model_metrics(latest)
    feature = _feature(latest)
    values = {
        "low_arm_impedance_percent": feature.get("low_arm_asymmetry_percent"),
        "high_arm_impedance_percent": feature.get("high_arm_asymmetry_percent"),
        "low_leg_impedance_percent": feature.get("low_leg_asymmetry_percent"),
        "high_leg_impedance_percent": feature.get("high_leg_asymmetry_percent"),
        "arm_muscle_percent": _percent_difference(
            metrics.get("left_arm_muscle_mass_kg"),
            metrics.get("right_arm_muscle_mass_kg"),
        ),
        "leg_muscle_percent": _percent_difference(
            metrics.get("left_leg_muscle_mass_kg"),
            metrics.get("right_leg_muscle_mass_kg"),
        ),
        "arm_fat_percent": _percent_difference(
            metrics.get("left_arm_fat_mass_kg"),
            metrics.get("right_arm_fat_mass_kg"),
        ),
        "leg_fat_percent": _percent_difference(
            metrics.get("left_leg_fat_mass_kg"),
            metrics.get("right_leg_fat_mass_kg"),
        ),
    }
    maximum = max(
        (abs(value) for value in values.values() if value is not None),
        default=0.0,
    )
    if maximum < 5:
        status = "本次左右信号接近"
    elif maximum < 10:
        status = "本次存在轻度左右差异"
    else:
        status = "本次左右差异较大，建议同条件复测"
    return {
        **{key: _rounded(value, 2) for key, value in values.items()},
        "status": status,
        "direction_note": "正值表示左侧高于右侧，负值表示右侧高于左侧",
        "clinical_limit": "单次左右差异可能来自握力、站姿、皮温和电极接触",
    }


def _trend_analysis(points: list[dict[str, Any]]) -> dict[str, Any]:
    latest = points[-1]
    recent_7 = points[-7:]
    recent_28 = points[-28:]
    trusted_weight = _median(point.get("weight_kg") for point in recent_7)
    first_time = points[0]["_datetime"]
    last_time = points[-1]["_datetime"]
    span_days = max(0.0, (last_time - first_time).total_seconds() / 86400.0)
    status, confidence = _data_status(len(points), span_days)
    change_7d = None
    if len(recent_7) >= 2:
        first_weight = _number(recent_7[0].get("weight_kg"))
        last_weight = _number(recent_7[-1].get("weight_kg"))
        if first_weight is not None and last_weight is not None:
            change_7d = last_weight - first_weight
    return {
        "measurement_count": sum(int(point["measurement_count"]) for point in points),
        "day_count": len(points),
        "span_days": round(span_days, 1),
        "baseline_status": status,
        "confidence": confidence,
        "trusted_weight_kg": _rounded(trusted_weight, 2),
        "weight_change_recent_kg": _rounded(change_7d, 2),
        "weight_slope_kg_week": _rounded(
            _linear_slope_per_week(recent_28, "weight_kg"), 3
        ),
        "body_fat_slope_pp_week": _rounded(
            _linear_slope_per_week(recent_28, "body_fat_percent"), 3
        ),
        "fat_mass_slope_kg_week": _rounded(
            _linear_slope_per_week(recent_28, "fat_mass_kg"), 3
        ),
        "fat_free_mass_slope_kg_week": _rounded(
            _linear_slope_per_week(recent_28, "fat_free_mass_kg"), 3
        ),
        "skeletal_muscle_slope_kg_week": _rounded(
            _linear_slope_per_week(recent_28, "skeletal_muscle_mass_kg"), 3
        ),
    }


def _hydration_analysis(points: list[dict[str, Any]]) -> dict[str, Any]:
    latest = points[-1]
    current_ratio = _number(latest.get("dual_frequency_ratio"))
    baseline = [
        point.get("dual_frequency_ratio")
        for point in points[-29:-1]
        if point.get("dual_frequency_ratio") is not None
    ]
    deviation = _robust_deviation(current_ratio, baseline)
    if deviation is None:
        return {
            "dual_frequency_ratio": _rounded(current_ratio, 5),
            "status": "建立个人双频基线",
            "disturbance_score": None,
            "confidence": "不足",
            "note": "至少需要 7 个不同日期；当前比值不直接等同于脱水或细胞内外水",
        }
    robust_z = abs(deviation["robust_z"])
    disturbance = min(100.0, robust_z * 25.0)
    if robust_z < 1.5:
        status = "接近个人水分/接触基线"
    elif robust_z < 2.5:
        status = "双频信号轻度偏离，建议同条件复测"
    else:
        status = "双频信号明显偏离，优先排查水分和接触条件"
    return {
        "dual_frequency_ratio": _rounded(current_ratio, 5),
        "baseline_ratio": _rounded(deviation["baseline_median"], 5),
        "relative_percent": _rounded(deviation["relative_percent"], 2),
        "robust_z": _rounded(deviation["robust_z"], 2),
        "disturbance_score": _rounded(disturbance, 1),
        "status": status,
        "confidence": "中" if len(baseline) < 14 else "较高",
        "note": "这是个人双频阻抗扰动信号，不是临床脱水、ECW 或 ICW 测量",
    }


def _recomposition_analysis(trend: dict[str, Any]) -> dict[str, Any]:
    fat_slope = _number(trend.get("fat_mass_slope_kg_week"))
    muscle_slope = _number(trend.get("skeletal_muscle_slope_kg_week"))
    fat_free_slope = _number(trend.get("fat_free_mass_slope_kg_week"))
    if fat_slope is None or (muscle_slope is None and fat_free_slope is None):
        return {
            "status": "样本不足，暂不判断身体重组",
            "confidence": "不足",
        }
    lean_slope = muscle_slope if muscle_slope is not None else fat_free_slope
    assert lean_slope is not None
    if fat_slope < -0.08 and lean_slope > 0.04:
        status = "脂肪下降、肌肉趋势上升"
    elif fat_slope < -0.08 and lean_slope >= -0.05:
        status = "减脂且去脂组织基本保持"
    elif fat_slope < -0.08 and lean_slope < -0.10:
        status = "脂肪下降但去脂组织也在下降，建议关注恢复与摄入"
    elif fat_slope > 0.08 and lean_slope > 0.04:
        status = "脂肪和肌肉均呈上升趋势"
    elif abs(fat_slope) <= 0.08 and abs(lean_slope) <= 0.05:
        status = "近期身体组成总体稳定"
    else:
        status = "变化方向尚不稳定"
    return {
        "status": status,
        "confidence": trend.get("confidence", "低"),
        "note": "趋势仍继承家用 BIA 模型误差，应结合围度、力量和训练记录理解",
    }


def _recovery_analysis(
    points: list[dict[str, Any]],
    hydration: dict[str, Any],
) -> dict[str, Any]:
    latest = points[-1]
    current_heart = _number(latest.get("heart_rate_bpm"))
    baseline_hearts = [
        point.get("heart_rate_bpm")
        for point in points[-29:-1]
        if point.get("heart_rate_bpm") is not None
    ]
    heart_deviation = _robust_deviation(current_heart, baseline_hearts)
    if heart_deviation is None or hydration.get("disturbance_score") is None:
        return {
            "score": None,
            "status": "建立晨起心率与双频基线",
            "confidence": "不足",
            "note": "该信号不含 HRV、睡眠和训练负荷，不能替代完整恢复评估",
        }
    heart_z = max(0.0, heart_deviation["robust_z"])
    hydration_penalty = min(30.0, float(hydration["disturbance_score"]) * 0.3)
    heart_penalty = min(40.0, heart_z * 14.0)
    score = max(0.0, 100.0 - hydration_penalty - heart_penalty)
    if score >= 85:
        status = "秤上恢复信号接近个人基线"
    elif score >= 65:
        status = "秤上恢复信号略有扰动"
    else:
        status = "秤上恢复信号偏离，建议结合主观感受并复测"
    return {
        "score": _rounded(score, 1),
        "status": status,
        "heart_rate_baseline_bpm": _rounded(
            heart_deviation["baseline_median"], 1
        ),
        "heart_rate_robust_z": _rounded(heart_deviation["robust_z"], 2),
        "confidence": "中" if len(baseline_hearts) < 14 else "较高",
        "note": "只使用秤上静态心率和阻抗扰动，不是训练准备度或疾病判断",
    }


def _fingerprint_analysis(points: list[dict[str, Any]]) -> dict[str, Any]:
    if len(points) < 8:
        return {
            "similarity_score": None,
            "status": "建立个人阻抗指纹",
            "confidence": "不足",
            "note": "只用于防止家庭成员误入档案，不是身份认证",
        }
    latest = points[-1]
    baseline = points[-29:-1]
    checks = {
        "weight_kg": 5.0,
        "dual_frequency_ratio": 4.0,
        "low_arm_asymmetry_percent": 12.0,
        "low_leg_asymmetry_percent": 12.0,
    }
    penalties = 0.0
    deviations: dict[str, float] = {}
    for key, tolerance in checks.items():
        current = _number(latest.get(key))
        center = _median(point.get(key) for point in baseline)
        if current is None or center is None:
            continue
        if key.endswith("_percent"):
            difference = abs(current - center)
        elif abs(center) > 1e-9:
            difference = abs(current - center) / abs(center) * 100.0
        else:
            difference = 0.0
        deviations[key] = difference
        penalties += min(30.0, difference / tolerance * 15.0)
    score = max(0.0, 100.0 - penalties)
    status = (
        "符合近期个人信号基线"
        if score >= 70
        else "与近期个人基线偏离，请确认用户和电极接触"
    )
    return {
        "similarity_score": _rounded(score, 1),
        "status": status,
        "confidence": "中" if len(points) < 15 else "较高",
        "deviations": {key: _rounded(value, 2) for key, value in deviations.items()},
        "note": "体重变化和训练也会改变阻抗指纹，因此只作误用提醒",
    }


def _change_explanation(
    points: list[dict[str, Any]],
    trend: dict[str, Any],
    hydration: dict[str, Any],
) -> str:
    if len(points) < 2:
        return "只有一个测量日，尚不能区分脂肪、水分和胃肠内容物变化"
    latest_weight = _number(points[-1].get("weight_kg"))
    previous_weight = _number(points[-2].get("weight_kg"))
    if latest_weight is None or previous_weight is None:
        return "体重趋势数据不足"
    delta = latest_weight - previous_weight
    if abs(delta) < 0.2:
        return "相邻测量日体重基本稳定"
    if hydration.get("disturbance_score") is not None and float(
        hydration["disturbance_score"]
    ) >= 50:
        return "体重变化伴随双频阻抗明显偏离，短期更像水分或接触扰动"
    fat_slope = _number(trend.get("fat_mass_slope_kg_week"))
    weight_slope = _number(trend.get("weight_slope_kg_week"))
    if fat_slope is not None and weight_slope is not None:
        if fat_slope < -0.08 and weight_slope < -0.10:
            return "多日体重与脂肪量趋势同向下降，较支持持续减脂"
        if fat_slope > 0.08 and weight_slope > 0.10:
            return "多日体重与脂肪量趋势同向上升"
    return "变化尚不能可靠归因；继续在同一时段、同一条件测量"


def analyze_measurements(
    records: list[dict[str, Any]],
    profile: dict[str, Any],
) -> dict[str, Any] | None:
    """Analyze accepted measurements ordered by measurement time."""
    usable = [
        record
        for record in records
        if record.get("measured_at") and _number(record.get("weight_kg")) is not None
    ]
    if not usable:
        return None
    usable.sort(key=lambda record: datetime.fromisoformat(str(record["measured_at"])))
    latest = usable[-1]
    features = [_feature(record) for record in usable]
    points = _daily_points(features)
    trend = _trend_analysis(points)
    hydration = _hydration_analysis(points)
    balance = _balance_analysis(latest)
    quality = _quality_analysis(usable, latest)
    recovery = _recovery_analysis(points, hydration)
    fingerprint = _fingerprint_analysis(points)
    recomposition = _recomposition_analysis(trend)
    alerts: list[str] = []
    if quality["score"] < 70:
        alerts.append("本次技术质量偏低，建议清洁电极并同条件复测")
    if hydration.get("disturbance_score") is not None and float(
        hydration["disturbance_score"]
    ) >= 65:
        alerts.append("双频阻抗连续基线比较出现明显偏离，请先复测")
    if fingerprint.get("similarity_score") is not None and float(
        fingerprint["similarity_score"]
    ) < 55:
        alerts.append("本次信号不像近期个人基线，请确认是否为本人测量")
    if "较大" in balance["status"]:
        alerts.append("本次左右信号差异较大；单次结果可能来自姿势或接触")

    return {
        "version": ANALYTICS_VERSION,
        "generated_for": str(latest["measured_at"]),
        "disclaimer": DISCLAIMER,
        "quality": quality,
        "structure": _structure_analysis(
            latest,
            float(profile.get("height_cm") or 0),
        ),
        "balance": balance,
        "trend": trend,
        "hydration": hydration,
        "recomposition": recomposition,
        "recovery": recovery,
        "fingerprint": fingerprint,
        "change_explanation": _change_explanation(points, trend, hydration),
        "alerts": alerts,
    }
