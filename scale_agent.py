#!/usr/bin/env python3
"""Local Body Scale collector with vendor-model replay and direct Notion sync.

The BLE connector remains the source of device packets. This agent adds:
  * strict acceptance checks for complete eight-electrode measurements;
  * durable SQLite storage and payload deduplication;
  * optional local replay of the device vendor's body-composition model;
  * direct, idempotent Notion API sync using a token held in macOS Keychain.

Raw BLE packets and all twelve impedance channels always stay on this Mac.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import signal
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from statistics import median
from typing import Any

from body_analytics import ANALYTICS_VERSION, analyze_measurements
from diet_analytics import (
    DIET_ANALYTICS_VERSION,
    analyze_diet_and_body,
    objective_training_text,
    select_daily_records,
)


BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "scale.sqlite3"
CONFIG_PATH = Path(
    os.environ.get("BODY_SCALE_CONFIG", str(BASE_DIR / "config.json"))
).expanduser()
CONNECTOR_PATH = BASE_DIR / "body-scale"
BODYCOMP_DIR = BASE_DIR / "bodycomp"
BODYCOMP_SCRIPT = BODYCOMP_DIR / "emulate_bodycomposition.py"
BODYCOMP_LIBRARY = BODYCOMP_DIR / "libbodycomposition.so"
BODYCOMP_SITE_PACKAGES = BODYCOMP_DIR / "site-packages"
BODYCOMP_PYTHON_CANDIDATES = (
    Path("/opt/homebrew/opt/python@3.12/bin/python3.12"),
    Path("/opt/homebrew/bin/python3.12"),
)
DEFAULT_CONFIG: dict[str, Any] = {
    "device": {"mac": "", "name": "Scale 3 Pro"},
    "profile": {
        "sex": "male",
        "birth_year": 1990,
        "height_cm": 175,
        "initial_weight_kg": 70.0,
    },
    "notion": {
        "detail_data_source_id": "",
        "daily_data_source_id": "",
        "detail_url": "",
        "daily_url": "",
    },
}


def load_config(path: Path = CONFIG_PATH) -> dict[str, Any]:
    config = json.loads(json.dumps(DEFAULT_CONFIG))
    if not path.exists():
        return config
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise SystemExit(f"配置文件无法读取：{path}：{error}") from error
    if not isinstance(loaded, dict):
        raise SystemExit(f"配置文件根节点必须是对象：{path}")
    for section in ("device", "profile", "notion"):
        value = loaded.get(section)
        if isinstance(value, dict):
            config[section].update(value)
    return config


CONFIG = load_config()
DEVICE = CONFIG["device"]
DEVICE_MAC = str(DEVICE.get("mac") or "").upper()
DEVICE_NAME = str(DEVICE.get("name") or "Scale 3 Pro")
PROFILE = CONFIG["profile"]
NOTION_CONFIG = CONFIG["notion"]
ALGORITHM_VERSION = "vendor-bodycomposition-replay-v1"
MODEL_EXPLANATION = (
    "本地设备厂商体成分模型重放；体重、双频阻抗和心率来自秤，"
    "其余体成分为模型估算，非医疗诊断。"
)
NOTION_API_BASE = "https://api.notion.com/v1"
NOTION_API_VERSION = "2026-03-11"
NOTION_KEYCHAIN_SERVICE = "com.loopengine.body-scale.notion"
DIET_REFRESH_INTERVAL_SECONDS = 30 * 60
NOTION_DETAIL_DATA_SOURCE_ID = str(
    NOTION_CONFIG.get("detail_data_source_id") or ""
)
NOTION_DAILY_DATA_SOURCE_ID = str(
    NOTION_CONFIG.get("daily_data_source_id") or ""
)
BODY_TYPE_LABELS = {
    5: "标准型",
}
BODY_SHAPE_LABELS = {
    0: "倒三角型",
}
IMPEDANCE_PATHS = (
    "left_foot_to_right_foot",
    "left_hand_to_right_hand",
    "left_hand_to_left_foot",
    "left_hand_to_right_foot",
    "right_hand_to_left_foot",
    "right_hand_to_right_foot",
)


def configuration_status() -> tuple[bool, list[str]]:
    problems: list[str] = []
    if not CONFIG_PATH.exists():
        problems.append("missing_config_json")
    if len(DEVICE_MAC.split(":")) != 6:
        problems.append("invalid_device_mac")
    if PROFILE.get("sex") not in {"male", "female"}:
        problems.append("invalid_profile_sex")
    try:
        birth_year = int(PROFILE.get("birth_year") or 0)
        height_cm = float(PROFILE.get("height_cm") or 0)
        initial_weight = float(PROFILE.get("initial_weight_kg") or 0)
    except (TypeError, ValueError):
        problems.append("invalid_profile_numbers")
    else:
        current_year = datetime.now().year
        if not current_year - 120 <= birth_year <= current_year - 5:
            problems.append("invalid_birth_year")
        if not 80 <= height_cm <= 250:
            problems.append("invalid_height")
        if not 30 <= initial_weight <= 300:
            problems.append("invalid_initial_weight")
    return not problems, problems


def require_configuration() -> None:
    ready, problems = configuration_status()
    if not ready:
        raise SystemExit(
            "体脂秤配置尚未完成（"
            + ", ".join(problems)
            + "）。请复制 config.example.json 为 config.json 并填写本机资料。"
        )


def notion_configuration_ready() -> bool:
    return bool(NOTION_DETAIL_DATA_SOURCE_ID and NOTION_DAILY_DATA_SOURCE_ID)


def connect(db_path: Path = DB_PATH) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(db_path, timeout=30)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA foreign_keys=ON")
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS measurements (
            id TEXT PRIMARY KEY,
            measured_at TEXT NOT NULL,
            recorded_at TEXT NOT NULL,
            weight_kg REAL,
            scale_body_fat_percent REAL,
            fat_mass_kg REAL,
            fat_free_mass_kg REAL,
            heart_rate_bpm INTEGER,
            low_whole_body_ohm REAL,
            high_whole_body_ohm REAL,
            low_impedance_json TEXT,
            high_impedance_json TEXT,
            segments_json TEXT,
            raw_packet_hex TEXT,
            payload_json TEXT NOT NULL,
            quality TEXT NOT NULL,
            quality_reasons_json TEXT NOT NULL,
            accepted INTEGER NOT NULL,
            sync_status TEXT NOT NULL,
            notion_page_id TEXT,
            notion_page_url TEXT,
            synced_at TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_measurements_sync
            ON measurements(sync_status, measured_at);
        CREATE TABLE IF NOT EXISTS diet_daily_context (
            date TEXT PRIMARY KEY,
            page_id TEXT NOT NULL,
            page_url TEXT,
            calories_low REAL,
            calories_high REAL,
            protein_low_g REAL,
            protein_high_g REAL,
            weight_kg REAL,
            breakfast_logged INTEGER NOT NULL,
            lunch_logged INTEGER NOT NULL,
            dinner_logged INTEGER NOT NULL,
            snack_logged INTEGER NOT NULL,
            training_logged INTEGER NOT NULL,
            sleep_logged INTEGER NOT NULL,
            duplicate_count INTEGER NOT NULL DEFAULT 0,
            fetched_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS component_cache (
            key TEXT PRIMARY KEY,
            value_json TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        """
    )
    existing_columns = {
        row["name"]
        for row in connection.execute("PRAGMA table_info(measurements)").fetchall()
    }
    migrations = {
        "model_json": "TEXT",
        "model_status": "TEXT",
        "model_version": "TEXT",
        "sync_error": "TEXT",
        "sync_attempts": "INTEGER NOT NULL DEFAULT 0",
        "last_sync_attempt_at": "TEXT",
        "sync_mode": "TEXT",
    }
    for name, declaration in migrations.items():
        if name not in existing_columns:
            connection.execute(
                f'ALTER TABLE measurements ADD COLUMN "{name}" {declaration}'
            )
    connection.commit()
    return connection


def local_iso(value: str | None) -> str:
    if value:
        try:
            parsed = datetime.fromisoformat(value)
            if parsed.tzinfo is None:
                parsed = parsed.astimezone()
            return parsed.isoformat(timespec="seconds")
        except ValueError:
            pass
    return datetime.now().astimezone().isoformat(timespec="seconds")


def latest_expected_weight(connection: sqlite3.Connection) -> float:
    row = connection.execute(
        """
        SELECT weight_kg
          FROM measurements
         WHERE accepted = 1 AND weight_kg IS NOT NULL
         ORDER BY measured_at DESC
         LIMIT 1
        """
    ).fetchone()
    return float(row["weight_kg"]) if row else float(PROFILE["initial_weight_kg"])


def numeric_list(value: Any) -> list[float]:
    if not isinstance(value, list):
        return []
    try:
        return [float(item) for item in value]
    except (TypeError, ValueError):
        return []


def body_path_average(raw_values: list[float]) -> float | None:
    # Channels 2...5 are the four hand-to-foot whole-body paths. Raw unit 0.1 Ω.
    if len(raw_values) != 6:
        return None
    return round(sum(raw_values[2:6]) / 4.0 / 10.0, 2)


def path_impedance_ohm(raw_values: list[float]) -> dict[str, float]:
    if len(raw_values) != len(IMPEDANCE_PATHS):
        return {}
    return {
        name: round(raw_values[index] / 10.0, 2)
        for index, name in enumerate(IMPEDANCE_PATHS)
    }


def evaluate(event: dict[str, Any], expected_weight: float) -> tuple[bool, str, list[str]]:
    reasons: list[str] = []
    weight = float(event.get("weight_kg") or 0)
    fat = float(event.get("scale_body_fat_percent") or 0)
    low = numeric_list(event.get("low_frequency_impedance_raw"))
    high = numeric_list(event.get("high_frequency_impedance_raw"))

    if event.get("event") != "measurement":
        reasons.append("not_measurement_event")
    if event.get("packet_type") != "dual_frequency_eight_electrode":
        reasons.append("not_complete_dual_frequency_packet")
    if int(event.get("bytes") or 0) != 38:
        reasons.append("unexpected_packet_length")
    if len(low) != 6 or len(high) != 6:
        reasons.append("missing_impedance_channels")
    if not 30.0 <= weight <= 300.0:
        reasons.append("weight_out_of_human_range")
    tolerance = max(8.0, expected_weight * 0.10)
    if weight and abs(weight - expected_weight) > tolerance:
        reasons.append("weight_far_from_recent_profile")
    if not 2.0 <= fat <= 60.0:
        reasons.append("body_fat_missing_or_implausible")
    if low and any(not 500 <= value <= 20000 for value in low):
        reasons.append("low_frequency_impedance_implausible")
    if high and any(not 500 <= value <= 20000 for value in high):
        reasons.append("high_frequency_impedance_implausible")
    if not event.get("timestamp"):
        reasons.append("missing_measurement_timestamp")

    accepted = not reasons
    return accepted, "高" if accepted else "拒绝", reasons


def measurement_id(event: dict[str, Any]) -> str:
    raw = str(event.get("raw") or "")
    material = f"{DEVICE_MAC}|{raw or json.dumps(event, sort_keys=True, ensure_ascii=False)}"
    return hashlib.sha256(material.encode("utf-8")).hexdigest()[:24]


def profile_age(measured_at: str) -> int:
    """Return the device model's integer age input for the measurement date."""
    measured = datetime.fromisoformat(measured_at)
    return max(18, measured.year - int(PROFILE["birth_year"]))


def bodycomp_python() -> Path | None:
    for candidate in BODYCOMP_PYTHON_CANDIDATES:
        if candidate.exists():
            return candidate
    return None


def bodycomp_runtime_status() -> tuple[bool, str]:
    missing: list[str] = []
    python = bodycomp_python()
    if python is None:
        missing.append("python3.12")
    for path, label in (
        (BODYCOMP_SCRIPT, "emulator"),
        (BODYCOMP_LIBRARY, "library"),
        (BODYCOMP_SITE_PACKAGES / "lief", "lief"),
        (BODYCOMP_SITE_PACKAGES / "unicorn", "unicorn"),
    ):
        if not path.exists():
            missing.append(label)
    return (not missing, "ready" if not missing else "missing:" + ",".join(missing))


def calculate_vendor_model(
    *,
    weight_kg: float,
    low_frequency_raw: list[float],
    high_frequency_raw: list[float],
    measured_at: str,
) -> tuple[dict[str, Any] | None, str, str | None]:
    ready, runtime_state = bodycomp_runtime_status()
    python = bodycomp_python()
    if not ready or python is None:
        return None, "unavailable", runtime_state
    if len(low_frequency_raw) != 6 or len(high_frequency_raw) != 6:
        return None, "invalid_input", "模型需要低频和高频各六路阻抗"

    command = [
        str(python),
        str(BODYCOMP_SCRIPT),
        str(BODYCOMP_LIBRARY),
        "--height",
        str(PROFILE["height_cm"]),
        "--weight",
        str(weight_kg),
        "--gender",
        "1" if PROFILE["sex"] == "male" else "0",
        "--age",
        str(profile_age(measured_at)),
        "--low",
        ",".join(str(round(value)) for value in low_frequency_raw),
        "--high",
        ",".join(str(round(value)) for value in high_frequency_raw),
    ]
    environment = os.environ.copy()
    existing_python_path = environment.get("PYTHONPATH")
    environment["PYTHONPATH"] = (
        str(BODYCOMP_SITE_PACKAGES)
        if not existing_python_path
        else f"{BODYCOMP_SITE_PACKAGES}:{existing_python_path}"
    )
    try:
        completed = subprocess.run(
            command,
            cwd=BODYCOMP_DIR,
            env=environment,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return None, "error", f"{type(error).__name__}: {error}"
    if completed.returncode != 0:
        message = (completed.stderr or completed.stdout or "模型进程失败").strip()
        return None, "error", message[-500:]
    try:
        result = json.loads(completed.stdout)
    except json.JSONDecodeError as error:
        return None, "error", f"模型输出不是 JSON：{error}"
    # The exported device function returns 2 for a successful eight-electrode,
    # dual-frequency calculation (and 0 for another valid calculation mode).
    if int(result.get("status", -1)) not in {0, 2}:
        return None, "error", f"设备模型返回状态 {result.get('status')}"

    metrics = result.get("metrics") or {}
    flags = result.get("flags") or {}
    body_type_code = int(flags.get("body_type_code", -1))
    body_shape_code = int(flags.get("body_shape_code", -1))
    result["version"] = ALGORITHM_VERSION
    result["explanation"] = MODEL_EXPLANATION
    result["body_type_label"] = BODY_TYPE_LABELS.get(
        body_type_code, f"代码 {body_type_code}"
    )
    result["body_shape_label"] = BODY_SHAPE_LABELS.get(
        body_shape_code, f"代码 {body_shape_code}"
    )
    # Keep the original high-precision output, but make sure all expected
    # display values are finite before they can reach SQLite or Notion.
    for section in (metrics, flags):
        for key, value in list(section.items()):
            if isinstance(value, float) and not (-1e12 < value < 1e12):
                section[key] = None
    return result, "ready", None


def ingest(event: dict[str, Any], db_path: Path = DB_PATH) -> dict[str, Any]:
    connection = connect(db_path)
    expected_weight = latest_expected_weight(connection)
    accepted, quality, reasons = evaluate(event, expected_weight)
    item_id = measurement_id(event)
    measured_at = local_iso(event.get("timestamp"))
    existing = connection.execute(
        "SELECT id, accepted, quality, measured_at, model_status FROM measurements WHERE id = ?",
        (item_id,),
    ).fetchone()
    if existing:
        connection.close()
        result = {
            "id": item_id,
            "inserted": False,
            "accepted": bool(existing["accepted"]),
            "quality": existing["quality"],
            "reasons": reasons,
            "measured_at": existing["measured_at"],
            "model_status": existing["model_status"],
        }
        print(
            json.dumps({"event": "stored_measurement", **result}, ensure_ascii=False),
            flush=True,
        )
        return result

    recorded_at = datetime.now().astimezone().isoformat(timespec="seconds")
    weight = float(event.get("weight_kg") or 0) or None
    fat = float(event.get("scale_body_fat_percent") or 0) or None
    fat_mass = round(weight * fat / 100.0, 4) if weight and fat else None
    fat_free_mass = round(weight - fat_mass, 4) if weight and fat_mass is not None else None
    heart = event.get("heart_rate_bpm")
    low = numeric_list(event.get("low_frequency_impedance_raw"))
    high = numeric_list(event.get("high_frequency_impedance_raw"))
    segments = {
        "low": event.get("low_frequency_segments"),
        "high": event.get("high_frequency_segments"),
    }
    model: dict[str, Any] | None = None
    model_status = "not_applicable"
    model_error: str | None = None
    if accepted and weight is not None:
        model, model_status, model_error = calculate_vendor_model(
            weight_kg=weight,
            low_frequency_raw=low,
            high_frequency_raw=high,
            measured_at=measured_at,
        )

    connection.execute(
        """
        INSERT INTO measurements (
            id, measured_at, recorded_at, weight_kg, scale_body_fat_percent,
            fat_mass_kg, fat_free_mass_kg, heart_rate_bpm,
            low_whole_body_ohm, high_whole_body_ohm,
            low_impedance_json, high_impedance_json, segments_json,
            raw_packet_hex, payload_json, quality, quality_reasons_json,
            accepted, sync_status, model_json, model_status, model_version,
            sync_error
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                  ?, ?, ?, ?)
        """,
        (
            item_id,
            measured_at,
            recorded_at,
            weight,
            fat,
            fat_mass,
            fat_free_mass,
            int(heart) if heart is not None else None,
            body_path_average(low),
            body_path_average(high),
            json.dumps(low, ensure_ascii=False),
            json.dumps(high, ensure_ascii=False),
            json.dumps(segments, ensure_ascii=False, sort_keys=True),
            event.get("raw"),
            json.dumps(event, ensure_ascii=False, sort_keys=True),
            quality,
            json.dumps(reasons, ensure_ascii=False),
            1 if accepted else 0,
            "pending" if accepted else "rejected",
            json.dumps(model, ensure_ascii=False, sort_keys=True) if model else None,
            model_status,
            ALGORITHM_VERSION if model else None,
            model_error,
        ),
    )
    inserted = True
    connection.commit()
    connection.close()
    result = {
        "id": item_id,
        "inserted": inserted,
        "accepted": accepted,
        "quality": quality,
        "reasons": reasons,
        "measured_at": measured_at,
        "model_status": model_status,
    }
    print(json.dumps({"event": "stored_measurement", **result}, ensure_ascii=False), flush=True)
    return result


def notion_record(
    row: sqlite3.Row,
    include_local_detail: bool = False,
    analytics: dict[str, Any] | None = None,
) -> dict[str, Any]:
    measured = datetime.fromisoformat(row["measured_at"])
    heart = row["heart_rate_bpm"]
    record = {
        "id": row["id"],
        "title": f"{measured:%Y-%m-%d %H:%M} · {row['weight_kg']:.2f} kg",
        "measured_at": row["measured_at"],
        "date": measured.date().isoformat(),
        "weight_kg": row["weight_kg"],
        "scale_body_fat_percent": row["scale_body_fat_percent"],
        "fat_mass_kg": row["fat_mass_kg"],
        "fat_free_mass_kg": row["fat_free_mass_kg"],
        "heart_rate_bpm": heart,
        "low_whole_body_ohm": row["low_whole_body_ohm"],
        "high_whole_body_ohm": row["high_whole_body_ohm"],
        "quality": row["quality"],
        "algorithm_version": row["model_version"] or ALGORITHM_VERSION,
        "source": "Mac直连",
        "model_status": row["model_status"],
    }
    try:
        model = json.loads(row["model_json"]) if row["model_json"] else None
    except (json.JSONDecodeError, TypeError):
        model = None
    if model:
        record["vendor_model"] = model
    if analytics:
        record["personal_analytics"] = analytics
    if include_local_detail:
        low_raw = json.loads(row["low_impedance_json"] or "[]")
        high_raw = json.loads(row["high_impedance_json"] or "[]")
        segments = json.loads(row["segments_json"] or "{}")
        record["low_frequency_impedance_ohm"] = path_impedance_ohm(low_raw)
        record["high_frequency_impedance_ohm"] = path_impedance_ohm(high_raw)
        record["low_frequency_segments"] = segments.get("low") or {}
        record["high_frequency_segments"] = segments.get("high") or {}
    return record


def measurement_attempt_record(row: sqlite3.Row) -> dict[str, Any]:
    try:
        reasons = json.loads(row["quality_reasons_json"] or "[]")
    except (json.JSONDecodeError, TypeError):
        reasons = ["quality_reason_unavailable"]
    return {
        "id": row["id"],
        "measured_at": row["measured_at"],
        "accepted": bool(row["accepted"]),
        "quality": row["quality"],
        "reasons": reasons,
    }


def analytics_measurement(row: sqlite3.Row) -> dict[str, Any]:
    try:
        model = json.loads(row["model_json"]) if row["model_json"] else None
    except (json.JSONDecodeError, TypeError):
        model = None
    try:
        segments = json.loads(row["segments_json"] or "{}")
    except (json.JSONDecodeError, TypeError):
        segments = {}
    try:
        low_raw = json.loads(row["low_impedance_json"] or "[]")
        high_raw = json.loads(row["high_impedance_json"] or "[]")
    except (json.JSONDecodeError, TypeError):
        low_raw, high_raw = [], []
    return {
        "id": row["id"],
        "measured_at": row["measured_at"],
        "weight_kg": row["weight_kg"],
        "scale_body_fat_percent": row["scale_body_fat_percent"],
        "fat_mass_kg": row["fat_mass_kg"],
        "fat_free_mass_kg": row["fat_free_mass_kg"],
        "heart_rate_bpm": row["heart_rate_bpm"],
        "low_whole_body_ohm": row["low_whole_body_ohm"],
        "high_whole_body_ohm": row["high_whole_body_ohm"],
        "low_frequency_impedance_raw": low_raw,
        "high_frequency_impedance_raw": high_raw,
        "low_frequency_segments": segments.get("low") or {},
        "high_frequency_segments": segments.get("high") or {},
        "vendor_model": model,
    }


def analytics_for_row(
    connection: sqlite3.Connection,
    row: sqlite3.Row,
) -> dict[str, Any] | None:
    rows = connection.execute(
        """
        SELECT *
          FROM measurements
         WHERE accepted = 1
           AND measured_at <= ?
         ORDER BY measured_at ASC
        """,
        (row["measured_at"],),
    ).fetchall()
    return analyze_measurements(
        [analytics_measurement(item) for item in rows],
        PROFILE,
    )


def backfill_models(db_path: Path = DB_PATH) -> dict[str, int]:
    connection = connect(db_path)
    rows = connection.execute(
        """
        SELECT *
          FROM measurements
         WHERE accepted = 1
           AND (
               model_status IS NULL
               OR model_status != 'ready'
               OR model_json IS NULL
               OR model_version IS NULL
               OR model_version != ?
           )
         ORDER BY measured_at ASC
        """,
        (ALGORITHM_VERSION,),
    ).fetchall()
    updated = 0
    failed = 0
    for row in rows:
        low = json.loads(row["low_impedance_json"] or "[]")
        high = json.loads(row["high_impedance_json"] or "[]")
        model, status, error = calculate_vendor_model(
            weight_kg=float(row["weight_kg"]),
            low_frequency_raw=low,
            high_frequency_raw=high,
            measured_at=row["measured_at"],
        )
        connection.execute(
            """
            UPDATE measurements
               SET model_json = ?,
                   model_status = ?,
                   model_version = ?,
                   sync_error = CASE
                       WHEN sync_status = 'pending' THEN ?
                       ELSE sync_error
                   END
             WHERE id = ?
            """,
            (
                json.dumps(model, ensure_ascii=False, sort_keys=True) if model else None,
                status,
                ALGORITHM_VERSION if model else None,
                error,
                row["id"],
            ),
        )
        if model:
            updated += 1
        else:
            failed += 1
    connection.commit()
    connection.close()
    result = {"examined": len(rows), "updated": updated, "failed": failed}
    print(json.dumps({"event": "model_backfill", **result}, ensure_ascii=False))
    return result


class NotionAPIError(RuntimeError):
    pass


class NotionUnknownOutcome(NotionAPIError):
    pass


NOTION_DETAIL_ANALYTICS_NUMBERS = (
    "技术质量分",
    "可信体重kg",
    "FMIkg/m²",
    "FFMIkg/m²",
    "ASMIkg/m²",
    "脂肪骨骼肌比",
    "躯干四肢脂肪比",
    "手臂肌肉左右差%",
    "腿部肌肉左右差%",
    "低频手臂阻抗左右差%",
    "高频手臂阻抗左右差%",
    "低频腿部阻抗左右差%",
    "高频腿部阻抗左右差%",
    "双频阻抗比",
    "水分接触扰动分",
    "秤上恢复信号分",
    "个人信号一致性分",
    "体重趋势kg/周",
    "体脂趋势百分点/周",
    "脂肪趋势kg/周",
    "去脂趋势kg/周",
    "骨骼肌趋势kg/周",
    "目标体重12%kg",
    "目标体重15%kg",
    "目标体重18%kg",
)
NOTION_DETAIL_ANALYTICS_TEXT = (
    "分析版本",
    "个人基线状态",
    "身体重组判断",
    "水分接触状态",
    "秤上恢复状态",
    "左右平衡状态",
    "变化解释",
    "个人分析提醒",
)
NOTION_DAILY_ANALYTICS_NUMBERS = (
    "可信体重kg",
    "体重趋势kg/周",
    "技术质量分",
    "水分接触扰动分",
    "秤上恢复信号分",
    "热量中值kcal",
    "蛋白质中值g",
    "蛋白质g/kg",
    "饮食记录完整度",
    "7日热量均值kcal",
    "7日蛋白质均值g",
    "饮食身体配对天数",
)
NOTION_DAILY_ANALYTICS_TEXT = (
    "身体重组判断",
    "水分接触状态",
    "个人分析提醒",
    "饮食分析版本",
    "饮食基线状态",
    "饮食记录状态",
    "饮食身体联合分析",
)
NOTION_DAILY_DIET_SOURCE_FIELDS = (
    "日期",
    "估算热量下限",
    "估算热量上限",
    "估算蛋白质下限g",
    "估算蛋白质上限g",
    "早餐",
    "午餐",
    "晚餐",
    "加餐",
    "训练",
    "睡眠",
)


def notion_token() -> str | None:
    try:
        completed = subprocess.run(
            [
                "/usr/bin/security",
                "find-generic-password",
                "-s",
                NOTION_KEYCHAIN_SERVICE,
                "-w",
            ],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    token = completed.stdout.strip()
    return token if completed.returncode == 0 and token else None


def notion_api(
    token: str,
    method: str,
    path: str,
    body: dict[str, Any] | None = None,
    *,
    timeout: int = 25,
) -> dict[str, Any]:
    data = (
        json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        if body is not None
        else None
    )
    request = urllib.request.Request(
        f"{NOTION_API_BASE}{path}",
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {token}",
            "Notion-Version": NOTION_API_VERSION,
            "Content-Type": "application/json",
            "User-Agent": "BodyScaleMac/1.0",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = response.read()
    except urllib.error.HTTPError as error:
        details = error.read().decode("utf-8", errors="replace")[:1000]
        raise NotionAPIError(f"Notion HTTP {error.code}: {details}") from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise NotionUnknownOutcome(f"Notion 网络状态未知：{error}") from error
    if not payload:
        return {}
    try:
        return json.loads(payload)
    except json.JSONDecodeError as error:
        raise NotionAPIError("Notion 返回了无法解析的响应") from error


def ensure_notion_schema(token: str) -> dict[str, Any]:
    if not notion_configuration_ready():
        raise NotionAPIError("config.json 尚未配置两个 Notion data_source_id")
    plans = (
        (
            "detail",
            NOTION_DETAIL_DATA_SOURCE_ID,
            NOTION_DETAIL_ANALYTICS_NUMBERS,
            NOTION_DETAIL_ANALYTICS_TEXT,
        ),
        (
            "daily",
            NOTION_DAILY_DATA_SOURCE_ID,
            NOTION_DAILY_ANALYTICS_NUMBERS,
            NOTION_DAILY_ANALYTICS_TEXT,
        ),
    )
    result: dict[str, Any] = {"added": {}, "verified": {}}
    for label, data_source_id, number_names, text_names in plans:
        before = notion_api(token, "GET", f"/data_sources/{data_source_id}")
        existing = set((before.get("properties") or {}).keys())
        additions: dict[str, Any] = {}
        for name in number_names:
            if name not in existing:
                additions[name] = {
                    "type": "number",
                    "number": {"format": "number"},
                }
        for name in text_names:
            if name not in existing:
                additions[name] = {"type": "rich_text", "rich_text": {}}
        if additions:
            notion_api(
                token,
                "PATCH",
                f"/data_sources/{data_source_id}",
                {"properties": additions},
            )
        after = notion_api(token, "GET", f"/data_sources/{data_source_id}")
        after_names = set((after.get("properties") or {}).keys())
        required = set(number_names) | set(text_names)
        missing = sorted(required - after_names)
        if missing:
            raise NotionAPIError(
                f"Notion {label} 数据源缺少分析字段：" + ", ".join(missing)
            )
        result["added"][label] = sorted(additions)
        result["verified"][label] = len(required)
        if label == "daily":
            missing_source = sorted(
                set(NOTION_DAILY_DIET_SOURCE_FIELDS) - after_names
            )
            result["verified"]["daily_diet_source"] = (
                len(NOTION_DAILY_DIET_SOURCE_FIELDS) if not missing_source else 0
            )
            result["diet_source_missing"] = missing_source
    return result


def require_diet_source_schema(token: str) -> None:
    source = notion_api(
        token,
        "GET",
        f"/data_sources/{NOTION_DAILY_DATA_SOURCE_ID}",
    )
    names = set((source.get("properties") or {}).keys())
    missing = sorted(set(NOTION_DAILY_DIET_SOURCE_FIELDS) - names)
    if missing:
        raise NotionAPIError(
            "Notion daily 数据源缺少饮食源字段：" + ", ".join(missing)
        )


def notion_rich_text(value: Any) -> dict[str, Any]:
    return {
        "rich_text": [
            {
                "type": "text",
                "text": {"content": str(value)[:2000]},
            }
        ]
    }


def notion_title(value: Any) -> dict[str, Any]:
    return {
        "title": [
            {
                "type": "text",
                "text": {"content": str(value)[:2000]},
            }
        ]
    }


def add_number(
    properties: dict[str, Any],
    name: str,
    value: Any,
    *,
    digits: int | None = None,
) -> None:
    if value is None:
        return
    number = float(value)
    if digits is not None:
        number = round(number, digits)
    properties[name] = {"number": number}


def model_parts(record: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    model = record.get("vendor_model") or {}
    return model.get("metrics") or {}, model.get("flags") or {}


def analytics_parts(record: dict[str, Any]) -> dict[str, Any]:
    analytics = record.get("personal_analytics")
    return analytics if isinstance(analytics, dict) else {}


def notion_detail_properties(
    record: dict[str, Any],
    daily_page_id: str | None,
) -> dict[str, Any]:
    metrics, flags = model_parts(record)
    model = record.get("vendor_model") or {}
    properties: dict[str, Any] = {
        "测量": notion_title(record["title"]),
        "测量时间": {"date": {"start": record["measured_at"]}},
        "记录ID": notion_rich_text(record["id"]),
        "算法版本": notion_rich_text(record["algorithm_version"]),
        "数据来源": {"select": {"name": record["source"]}},
        "测量质量": {"select": {"name": record["quality"]}},
        "模型说明": notion_rich_text(MODEL_EXPLANATION),
    }
    analytics = analytics_parts(record)
    if analytics:
        properties["分析版本"] = notion_rich_text(
            analytics.get("version", ANALYTICS_VERSION)
        )
    if daily_page_id:
        properties["每日记录"] = {"relation": [{"id": daily_page_id}]}

    add_number(properties, "体重kg", record.get("weight_kg"), digits=2)
    add_number(
        properties,
        "秤体脂率%",
        record.get("scale_body_fat_percent"),
        digits=2,
    )
    add_number(
        properties,
        "脂肪量kg",
        metrics.get("fat_mass_kg", record.get("fat_mass_kg")),
        digits=4,
    )
    add_number(
        properties,
        "去脂体重kg",
        metrics.get("fat_free_mass_kg", record.get("fat_free_mass_kg")),
        digits=4,
    )
    add_number(properties, "心率bpm", record.get("heart_rate_bpm"))
    add_number(
        properties,
        "低频全身阻抗Ω",
        record.get("low_whole_body_ohm"),
        digits=2,
    )
    add_number(
        properties,
        "高频全身阻抗Ω",
        record.get("high_whole_body_ohm"),
        digits=2,
    )

    metric_columns = {
        "BMI": ("bmi", 2),
        "模型体脂率%": ("body_fat_percent", 4),
        "肌肉量kg": ("muscle_mass_kg", 4),
        "骨骼肌量kg": ("skeletal_muscle_mass_kg", 4),
        "四肢骨骼肌指数kg/m²": ("skeletal_muscle_index_kg_m2", 4),
        "水分率%": ("total_body_water_percent", 4),
        "水分量kg": ("total_body_water_mass_kg", 4),
        "蛋白质率%": ("protein_percent", 4),
        "蛋白质量kg": ("protein_mass_kg", 4),
        "骨盐量kg": ("bone_or_inorganic_salt_mass_kg", 4),
        "内脏脂肪指数": ("visceral_fat", 4),
        "推测腰臀比": ("waist_hip_ratio", 4),
        "左臂肌肉kg": ("left_arm_muscle_mass_kg", 4),
        "右臂肌肉kg": ("right_arm_muscle_mass_kg", 4),
        "左腿肌肉kg": ("left_leg_muscle_mass_kg", 4),
        "右腿肌肉kg": ("right_leg_muscle_mass_kg", 4),
        "躯干肌肉kg": ("trunk_muscle_mass_kg", 4),
        "左臂脂肪kg": ("left_arm_fat_mass_kg", 4),
        "右臂脂肪kg": ("right_arm_fat_mass_kg", 4),
        "左腿脂肪kg": ("left_leg_fat_mass_kg", 4),
        "右腿脂肪kg": ("right_leg_fat_mass_kg", 4),
        "躯干脂肪kg": ("trunk_fat_mass_kg", 4),
    }
    for column, (metric, digits) in metric_columns.items():
        add_number(properties, column, metrics.get(metric), digits=digits)

    flag_columns = {
        "基础代谢kcal/日": "basal_metabolic_rate_kcal",
        "内脏脂肪等级": "visceral_fat_display_level",
        "身体得分": "score",
        "身体年龄": "body_age",
    }
    for column, flag in flag_columns.items():
        add_number(properties, column, flags.get(flag))
    if model:
        properties["身体类型"] = notion_rich_text(model.get("body_type_label", "—"))
        properties["身材类型"] = notion_rich_text(model.get("body_shape_label", "—"))

    if analytics:
        quality = analytics.get("quality") or {}
        structure = analytics.get("structure") or {}
        balance = analytics.get("balance") or {}
        trend = analytics.get("trend") or {}
        hydration = analytics.get("hydration") or {}
        recovery = analytics.get("recovery") or {}
        fingerprint = analytics.get("fingerprint") or {}
        recomposition = analytics.get("recomposition") or {}
        target_weights = (
            structure.get("target_weight_kg_by_body_fat_percent") or {}
        )

        number_columns = {
            "技术质量分": quality.get("score"),
            "可信体重kg": trend.get("trusted_weight_kg"),
            "FMIkg/m²": structure.get("fmi_kg_m2"),
            "FFMIkg/m²": structure.get("ffmi_kg_m2"),
            "ASMIkg/m²": structure.get("asmi_kg_m2"),
            "脂肪骨骼肌比": structure.get("fat_to_skeletal_muscle_ratio"),
            "躯干四肢脂肪比": structure.get("trunk_to_limb_fat_ratio"),
            "手臂肌肉左右差%": balance.get("arm_muscle_percent"),
            "腿部肌肉左右差%": balance.get("leg_muscle_percent"),
            "低频手臂阻抗左右差%": balance.get("low_arm_impedance_percent"),
            "高频手臂阻抗左右差%": balance.get("high_arm_impedance_percent"),
            "低频腿部阻抗左右差%": balance.get("low_leg_impedance_percent"),
            "高频腿部阻抗左右差%": balance.get("high_leg_impedance_percent"),
            "双频阻抗比": hydration.get("dual_frequency_ratio"),
            "水分接触扰动分": hydration.get("disturbance_score"),
            "秤上恢复信号分": recovery.get("score"),
            "个人信号一致性分": fingerprint.get("similarity_score"),
            "体重趋势kg/周": trend.get("weight_slope_kg_week"),
            "体脂趋势百分点/周": trend.get("body_fat_slope_pp_week"),
            "脂肪趋势kg/周": trend.get("fat_mass_slope_kg_week"),
            "去脂趋势kg/周": trend.get("fat_free_mass_slope_kg_week"),
            "骨骼肌趋势kg/周": trend.get("skeletal_muscle_slope_kg_week"),
            "目标体重12%kg": target_weights.get("12"),
            "目标体重15%kg": target_weights.get("15"),
            "目标体重18%kg": target_weights.get("18"),
        }
        for column, value in number_columns.items():
            add_number(properties, column, value, digits=4)

        rich_columns = {
            "个人基线状态": trend.get("baseline_status"),
            "身体重组判断": recomposition.get("status"),
            "水分接触状态": hydration.get("status"),
            "秤上恢复状态": recovery.get("status"),
            "左右平衡状态": balance.get("status"),
            "变化解释": analytics.get("change_explanation"),
            "个人分析提醒": "；".join(analytics.get("alerts") or []) or "无",
        }
        for column, value in rich_columns.items():
            if value:
                properties[column] = notion_rich_text(value)
    return properties


def notion_daily_properties(record: dict[str, Any]) -> dict[str, Any]:
    metrics, _flags = model_parts(record)
    measured = datetime.fromisoformat(record["measured_at"])
    properties: dict[str, Any] = {
        "记录": notion_title(f"{record['date']} 减脂日记录"),
        "日期": {"date": {"start": record["date"]}},
        "测量时间": notion_rich_text(f"{measured:%H:%M}"),
    }
    add_number(properties, "体重kg", record.get("weight_kg"), digits=2)
    add_number(
        properties,
        "体脂率%",
        record.get("scale_body_fat_percent"),
        digits=2,
    )
    add_number(
        properties,
        "去脂体重kg",
        metrics.get("fat_free_mass_kg", record.get("fat_free_mass_kg")),
        digits=4,
    )
    add_number(
        properties,
        "骨骼肌量kg",
        metrics.get("skeletal_muscle_mass_kg"),
        digits=4,
    )
    if measured.hour <= 10:
        add_number(properties, "晨起心率", record.get("heart_rate_bpm"))
    analytics = analytics_parts(record)
    if analytics:
        trend = analytics.get("trend") or {}
        hydration = analytics.get("hydration") or {}
        recovery = analytics.get("recovery") or {}
        recomposition = analytics.get("recomposition") or {}
        quality = analytics.get("quality") or {}
        add_number(
            properties,
            "可信体重kg",
            trend.get("trusted_weight_kg"),
            digits=2,
        )
        add_number(
            properties,
            "体重趋势kg/周",
            trend.get("weight_slope_kg_week"),
            digits=3,
        )
        add_number(
            properties,
            "技术质量分",
            quality.get("score"),
        )
        add_number(
            properties,
            "水分接触扰动分",
            hydration.get("disturbance_score"),
            digits=1,
        )
        add_number(
            properties,
            "秤上恢复信号分",
            recovery.get("score"),
            digits=1,
        )
        properties["身体重组判断"] = notion_rich_text(
            recomposition.get("status", "样本不足")
        )
        properties["水分接触状态"] = notion_rich_text(
            hydration.get("status", "样本不足")
        )
        properties["个人分析提醒"] = notion_rich_text(
            "；".join(analytics.get("alerts") or []) or "无"
        )
    return properties


def query_notion_by_record_id(token: str, item_id: str) -> dict[str, Any] | None:
    response = notion_api(
        token,
        "POST",
        f"/data_sources/{NOTION_DETAIL_DATA_SOURCE_ID}/query",
        {
            "filter": {
                "property": "记录ID",
                "rich_text": {"equals": item_id},
            },
            "page_size": 2,
        },
    )
    results = response.get("results") or []
    if len(results) > 1:
        raise NotionAPIError(f"记录ID {item_id} 在 Notion 中出现重复")
    return results[0] if results else None


def query_notion_daily(token: str, date_value: str) -> dict[str, Any] | None:
    response = notion_api(
        token,
        "POST",
        f"/data_sources/{NOTION_DAILY_DATA_SOURCE_ID}/query",
        {
            "filter": {
                "property": "日期",
                "date": {"equals": date_value},
            },
            "page_size": 100,
        },
    )
    results = response.get("results") or []
    if not results:
        return None
    records = [notion_daily_page_record(page) for page in results]
    selected, _duplicates = select_daily_records(records)
    if not selected:
        return results[0]
    selected_id = selected[0].get("page_id")
    return next(
        (page for page in results if page.get("id") == selected_id),
        results[0],
    )


def find_or_create_daily(token: str, record: dict[str, Any]) -> dict[str, Any]:
    existing = query_notion_daily(token, record["date"])
    if existing:
        return existing
    try:
        return notion_api(
            token,
            "POST",
            "/pages",
            {
                "parent": {
                    "type": "data_source_id",
                    "data_source_id": NOTION_DAILY_DATA_SOURCE_ID,
                },
                "properties": notion_daily_properties(record),
            },
        )
    except NotionUnknownOutcome:
        # A lost HTTP response may still mean the create committed. Reconcile by
        # the stable date before allowing any future create attempt.
        reconciled = query_notion_daily(token, record["date"])
        if reconciled:
            return reconciled
        raise


def rich_text_plain(property_value: dict[str, Any] | None) -> str:
    if not property_value:
        return ""
    items = property_value.get("rich_text") or property_value.get("title") or []
    return "".join(str(item.get("plain_text") or "") for item in items)


def notion_property_number(properties: dict[str, Any], name: str) -> float | None:
    value = (properties.get(name) or {}).get("number")
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def notion_property_date(properties: dict[str, Any], name: str) -> str | None:
    start = ((properties.get(name) or {}).get("date") or {}).get("start")
    return str(start)[:10] if start else None


def notion_daily_page_record(page: dict[str, Any]) -> dict[str, Any]:
    properties = page.get("properties") or {}
    breakfast = rich_text_plain(properties.get("早餐")).strip()
    lunch = rich_text_plain(properties.get("午餐")).strip()
    dinner = rich_text_plain(properties.get("晚餐")).strip()
    snack = rich_text_plain(properties.get("加餐")).strip()
    training = rich_text_plain(properties.get("训练")).strip()
    sleep = rich_text_plain(properties.get("睡眠")).strip()
    return {
        "date": notion_property_date(properties, "日期"),
        "page_id": page.get("id"),
        "page_url": page.get("url"),
        "last_edited_time": page.get("last_edited_time"),
        "calories_low": notion_property_number(properties, "估算热量下限"),
        "calories_high": notion_property_number(properties, "估算热量上限"),
        "protein_low_g": notion_property_number(properties, "估算蛋白质下限g"),
        "protein_high_g": notion_property_number(properties, "估算蛋白质上限g"),
        "weight_kg": notion_property_number(properties, "体重kg"),
        "fat_free_mass_kg": notion_property_number(properties, "去脂体重kg"),
        "skeletal_muscle_mass_kg": notion_property_number(
            properties, "骨骼肌量kg"
        ),
        "breakfast_text": breakfast,
        "lunch_text": lunch,
        "dinner_text": dinner,
        "snack_text": snack,
        "training_text": training,
        "breakfast_logged": bool(breakfast),
        "lunch_logged": bool(lunch),
        "dinner_logged": bool(dinner),
        "snack_logged": bool(snack),
        "training_logged": bool(objective_training_text(training)),
        "sleep_logged": bool(sleep),
    }


def query_all_notion_daily_pages(token: str) -> list[dict[str, Any]]:
    pages: list[dict[str, Any]] = []
    cursor: str | None = None
    while True:
        body: dict[str, Any] = {
            "page_size": 100,
            "sorts": [{"property": "日期", "direction": "ascending"}],
        }
        if cursor:
            body["start_cursor"] = cursor
        response = notion_api(
            token,
            "POST",
            f"/data_sources/{NOTION_DAILY_DATA_SOURCE_ID}/query",
            body,
        )
        pages.extend(response.get("results") or [])
        if not response.get("has_more"):
            break
        cursor = response.get("next_cursor")
        if not cursor:
            break
    return pages


def local_body_days(connection: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = connection.execute(
        """
        SELECT *
          FROM measurements
         WHERE accepted = 1
         ORDER BY measured_at ASC
        """
    ).fetchall()
    grouped: dict[str, dict[str, list[float]]] = {}
    for row in rows:
        day_value = local_iso(row["measured_at"])[:10]
        values = grouped.setdefault(
            day_value,
            {"weight": [], "fat_free": [], "skeletal_muscle": []},
        )
        if row["weight_kg"] is not None:
            values["weight"].append(float(row["weight_kg"]))
        model: dict[str, Any] = {}
        try:
            model = json.loads(row["model_json"]) if row["model_json"] else {}
        except (json.JSONDecodeError, TypeError):
            model = {}
        metrics = model.get("metrics") or {}
        model_ffm = metrics.get("fat_free_mass_kg")
        model_skeletal = metrics.get("skeletal_muscle_mass_kg")
        if model_ffm is not None:
            values["fat_free"].append(float(model_ffm))
        elif row["fat_free_mass_kg"] is not None:
            values["fat_free"].append(float(row["fat_free_mass_kg"]))
        if model_skeletal is not None:
            values["skeletal_muscle"].append(float(model_skeletal))
    result: list[dict[str, Any]] = []
    for day_value, values in sorted(grouped.items()):
        result.append(
            {
                "date": day_value,
                "weight_kg": (
                    round(median(values["weight"]), 4)
                    if values["weight"]
                    else None
                ),
                "fat_free_mass_kg": (
                    round(median(values["fat_free"]), 4)
                    if values["fat_free"]
                    else None
                ),
                "skeletal_muscle_mass_kg": (
                    round(median(values["skeletal_muscle"]), 4)
                    if values["skeletal_muscle"]
                    else None
                ),
            }
        )
    return result


def merge_body_days(
    notion_records: list[dict[str, Any]],
    local_days: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Merge historic Notion body values with fresher local measurements."""

    selected, _duplicates = select_daily_records(notion_records)
    merged: dict[str, dict[str, Any]] = {}
    for record in selected:
        if not record.get("date"):
            continue
        merged[record["date"]] = {
            "date": record["date"],
            "weight_kg": record.get("weight_kg"),
            "fat_free_mass_kg": record.get("fat_free_mass_kg"),
            "skeletal_muscle_mass_kg": record.get("skeletal_muscle_mass_kg"),
        }
    for local in local_days:
        day_value = str(local.get("date") or "")[:10]
        if not day_value:
            continue
        target = merged.setdefault(day_value, {"date": day_value})
        for name in (
            "weight_kg",
            "fat_free_mass_kg",
            "skeletal_muscle_mass_kg",
        ):
            if local.get(name) is not None:
                target[name] = local[name]
    return [merged[key] for key in sorted(merged)]


def cache_value(
    connection: sqlite3.Connection,
    key: str,
    value: dict[str, Any],
) -> None:
    connection.execute(
        """
        INSERT INTO component_cache(key, value_json, updated_at)
        VALUES (?, ?, ?)
        ON CONFLICT(key) DO UPDATE SET
            value_json = excluded.value_json,
            updated_at = excluded.updated_at
        """,
        (
            key,
            json.dumps(value, ensure_ascii=False, sort_keys=True),
            datetime.now().astimezone().isoformat(timespec="seconds"),
        ),
    )


def cached_value(
    connection: sqlite3.Connection,
    key: str,
) -> dict[str, Any] | None:
    row = connection.execute(
        "SELECT value_json FROM component_cache WHERE key = ?",
        (key,),
    ).fetchone()
    if not row:
        return None
    try:
        value = json.loads(row["value_json"])
    except (json.JSONDecodeError, TypeError):
        return None
    return value if isinstance(value, dict) else None


def store_diet_context(
    connection: sqlite3.Connection,
    records: list[dict[str, Any]],
    analysis: dict[str, Any],
) -> None:
    selected, _duplicates = select_daily_records(records)
    fetched_at = datetime.now().astimezone().isoformat(timespec="seconds")
    connection.execute("DELETE FROM diet_daily_context")
    for record in selected:
        if not record.get("date") or not record.get("page_id"):
            continue
        connection.execute(
            """
            INSERT INTO diet_daily_context(
                date, page_id, page_url,
                calories_low, calories_high,
                protein_low_g, protein_high_g, weight_kg,
                breakfast_logged, lunch_logged, dinner_logged, snack_logged,
                training_logged, sleep_logged, duplicate_count, fetched_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record["date"],
                record["page_id"],
                record.get("page_url"),
                record.get("calories_low"),
                record.get("calories_high"),
                record.get("protein_low_g"),
                record.get("protein_high_g"),
                record.get("weight_kg"),
                int(bool(record.get("breakfast_logged"))),
                int(bool(record.get("lunch_logged"))),
                int(bool(record.get("dinner_logged"))),
                int(bool(record.get("snack_logged"))),
                int(bool(record.get("training_logged"))),
                int(bool(record.get("sleep_logged"))),
                int(record.get("duplicate_count") or 0),
                fetched_at,
            ),
        )
    cache_value(connection, "diet_analytics", analysis)
    connection.commit()


def diet_notion_properties(
    day_analysis: dict[str, Any],
    overall: dict[str, Any],
) -> dict[str, Any]:
    properties: dict[str, Any] = {
        "饮食分析版本": notion_rich_text(DIET_ANALYTICS_VERSION),
        "饮食基线状态": notion_rich_text(day_analysis["baseline_status"]),
        "饮食记录状态": notion_rich_text(
            "已完成并纳入滚动统计"
            if day_analysis["is_finalized"]
            else "今日记录进行中，暂不纳入滚动统计"
        ),
        "饮食身体联合分析": notion_rich_text(
            (
                (overall.get("body_pairing") or {}).get("explanation")
                or "联合样本积累中"
            )
            if day_analysis["date"] == (overall.get("latest") or {}).get("date")
            else day_analysis.get("joint_status", "联合样本积累中")
        ),
    }
    add_number(
        properties,
        "热量中值kcal",
        day_analysis.get("calories_mid_kcal"),
        digits=1,
    )
    add_number(
        properties,
        "蛋白质中值g",
        day_analysis.get("protein_mid_g"),
        digits=1,
    )
    add_number(
        properties,
        "蛋白质g/kg",
        day_analysis.get("protein_g_per_kg"),
        digits=3,
    )
    add_number(
        properties,
        "饮食记录完整度",
        day_analysis.get("record_completeness"),
        digits=1,
    )
    rolling = day_analysis.get("rolling_7") or {}
    add_number(
        properties,
        "7日热量均值kcal",
        rolling.get("calories_mid_kcal"),
        digits=1,
    )
    add_number(
        properties,
        "7日蛋白质均值g",
        rolling.get("protein_mid_g"),
        digits=1,
    )
    add_number(
        properties,
        "饮食身体配对天数",
        day_analysis.get("paired_day_count"),
    )
    return properties


def verify_diet_page(
    page: dict[str, Any],
    day_analysis: dict[str, Any],
) -> None:
    properties = page.get("properties") or {}
    version = rich_text_plain(properties.get("饮食分析版本"))
    if version != DIET_ANALYTICS_VERSION:
        raise NotionAPIError("Notion 回读饮食分析版本不一致")
    expected = day_analysis.get("calories_mid_kcal")
    actual = notion_property_number(properties, "热量中值kcal")
    if expected is not None and (
        actual is None or abs(float(actual) - float(expected)) > 0.11
    ):
        raise NotionAPIError("Notion 回读热量中值不一致")


def refresh_diet_context(
    token: str,
    db_path: Path = DB_PATH,
    *,
    schema_checked: bool = False,
    writeback: bool = True,
) -> dict[str, Any]:
    if writeback and not schema_checked:
        ensure_notion_schema(token)
    require_diet_source_schema(token)
    pages = query_all_notion_daily_pages(token)
    records = [notion_daily_page_record(page) for page in pages]
    connection = connect(db_path)
    try:
        body_days = merge_body_days(records, local_body_days(connection))
        analysis = analyze_diet_and_body(
            records,
            body_days,
            fallback_weight_kg=float(PROFILE["initial_weight_kg"]),
        )
        if not writeback:
            analysis["notion_writeback"] = {
                "examined": 0,
                "updated": 0,
                "failed": 0,
                "skipped": True,
            }
        store_diet_context(connection, records, analysis)
    finally:
        connection.close()

    if not writeback:
        return analysis

    updated = 0
    errors: list[dict[str, str]] = []
    for day_analysis in analysis.get("daily") or []:
        page_id = day_analysis.get("page_id")
        if not page_id:
            continue
        try:
            try:
                notion_api(
                    token,
                    "PATCH",
                    f"/pages/{page_id}",
                    {"properties": diet_notion_properties(day_analysis, analysis)},
                )
            except NotionUnknownOutcome:
                pass
            page = notion_api(token, "GET", f"/pages/{page_id}")
            verify_diet_page(page, day_analysis)
            updated += 1
        except Exception as error:
            errors.append(
                {
                    "date": str(day_analysis.get("date") or ""),
                    "error": f"{type(error).__name__}: {error}",
                }
            )
    analysis["notion_writeback"] = {
        "examined": len(analysis.get("daily") or []),
        "updated": updated,
        "failed": len(errors),
        "errors": errors,
    }
    connection = connect(db_path)
    cache_value(connection, "diet_analytics", analysis)
    connection.commit()
    connection.close()
    return analysis


def diet_refresh_status(analysis: dict[str, Any]) -> dict[str, Any]:
    writeback = analysis.get("notion_writeback") or {}
    pairing = analysis.get("body_pairing") or {}
    return {
        "refreshed": True,
        "version": analysis.get("version"),
        "day_count": analysis.get("day_count", 0),
        "finalized_day_count": analysis.get("finalized_day_count", 0),
        "duplicate_page_count": analysis.get("duplicate_page_count", 0),
        "baseline_status": analysis.get("baseline_status"),
        "body_pair_count": pairing.get("lag_pair_count", 0),
        "examined": writeback.get("examined", 0),
        "updated": writeback.get("updated", 0),
        "failed": writeback.get("failed", 0),
        "errors": writeback.get("errors") or [],
    }


def diet_menu_snapshot(
    analysis: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Return UI-safe aggregate data without Notion page identifiers."""

    if not analysis:
        return None
    snapshot = {
        key: value
        for key, value in analysis.items()
        if key not in {"daily", "duplicate_dates", "notion_writeback"}
    }
    safe_record_fields = {
        "date",
        "is_finalized",
        "meal_count",
        "calories_mid_kcal",
        "protein_mid_g",
        "breakfast",
        "lunch",
        "dinner",
        "snack",
        "training",
        "training_logged",
        "sleep_logged",
    }
    safe_latest_fields = safe_record_fields | {
        "record_completeness",
        "calories_low",
        "calories_high",
        "protein_low_g",
        "protein_high_g",
        "protein_g_per_kg",
    }
    if isinstance(analysis.get("latest"), dict):
        snapshot["latest"] = {
            key: value
            for key, value in analysis["latest"].items()
            if key in safe_latest_fields
        }
    if isinstance(analysis.get("latest_training"), dict):
        snapshot["latest_training"] = {
            key: value
            for key, value in analysis["latest_training"].items()
            if key in {"date", "training"}
        }
    snapshot["recent_records"] = [
        {
            key: value
            for key, value in record.items()
            if key in safe_record_fields
        }
        for record in (analysis.get("recent_records") or [])
        if isinstance(record, dict)
    ]
    writeback = analysis.get("notion_writeback") or {}
    snapshot["notion_writeback"] = {
        "examined": writeback.get("examined", 0),
        "updated": writeback.get("updated", 0),
        "failed": writeback.get("failed", 0),
    }
    return snapshot


def diet_refresh_due(
    db_path: Path = DB_PATH,
    *,
    max_age_seconds: int = DIET_REFRESH_INTERVAL_SECONDS,
) -> bool:
    connection = connect(db_path)
    row = connection.execute(
        "SELECT updated_at FROM component_cache WHERE key = 'diet_analytics'"
    ).fetchone()
    connection.close()
    if not row:
        return True
    try:
        updated = datetime.fromisoformat(row["updated_at"])
        now = datetime.now().astimezone()
        if updated.tzinfo is None:
            updated = updated.astimezone()
        return (now - updated).total_seconds() >= max_age_seconds
    except (TypeError, ValueError):
        return True


def refresh_diet_if_due(
    token: str,
    db_path: Path = DB_PATH,
    *,
    force: bool = False,
    schema_checked: bool = False,
    writeback: bool = False,
) -> dict[str, Any]:
    if not force and not diet_refresh_due(db_path):
        return {"refreshed": False, "reason": "cache_fresh"}
    analysis = refresh_diet_context(
        token,
        db_path,
        schema_checked=schema_checked,
        writeback=writeback,
    )
    return diet_refresh_status(analysis)


def verify_notion_page(page: dict[str, Any], record: dict[str, Any]) -> None:
    properties = page.get("properties") or {}
    actual_id = rich_text_plain(properties.get("记录ID"))
    weight = (properties.get("体重kg") or {}).get("number")
    body_fat = (properties.get("秤体脂率%") or {}).get("number")
    if actual_id != record["id"]:
        raise NotionAPIError("Notion 回读记录ID不一致")
    if weight is None or abs(float(weight) - float(record["weight_kg"])) > 0.01:
        raise NotionAPIError("Notion 回读体重不一致")
    expected_fat = record.get("scale_body_fat_percent")
    if expected_fat is not None and (
        body_fat is None or abs(float(body_fat) - float(expected_fat)) > 0.01
    ):
        raise NotionAPIError("Notion 回读体脂率不一致")
    if record.get("vendor_model"):
        algorithm = rich_text_plain(properties.get("算法版本"))
        bmi = (properties.get("BMI") or {}).get("number")
        expected_bmi = (record["vendor_model"].get("metrics") or {}).get("bmi")
        if algorithm != record["algorithm_version"]:
            raise NotionAPIError("Notion 回读算法版本不一致")
        if expected_bmi is not None and (
            bmi is None or abs(float(bmi) - float(expected_bmi)) > 0.01
        ):
            raise NotionAPIError("Notion 回读模型 BMI 不一致")
    analytics = analytics_parts(record)
    if analytics:
        analysis_version = rich_text_plain(properties.get("分析版本"))
        if analysis_version != analytics.get("version", ANALYTICS_VERSION):
            raise NotionAPIError("Notion 回读个人分析版本不一致")
        expected_trusted = (analytics.get("trend") or {}).get("trusted_weight_kg")
        trusted = (properties.get("可信体重kg") or {}).get("number")
        if expected_trusted is not None and (
            trusted is None
            or abs(float(trusted) - float(expected_trusted)) > 0.01
        ):
            raise NotionAPIError("Notion 回读可信体重不一致")


def mark_sync_failure(item_id: str, error: str, db_path: Path) -> None:
    connection = connect(db_path)
    connection.execute(
        """
        UPDATE measurements
           SET sync_error = ?,
               sync_attempts = COALESCE(sync_attempts, 0) + 1,
               last_sync_attempt_at = ?,
               sync_mode = 'direct-notion-api'
         WHERE id = ?
        """,
        (
            error[-1000:],
            datetime.now().astimezone().isoformat(timespec="seconds"),
            item_id,
        ),
    )
    connection.commit()
    connection.close()


def sync_one_to_notion(
    row: sqlite3.Row,
    token: str,
    db_path: Path,
) -> dict[str, Any]:
    analytics_connection = connect(db_path)
    try:
        analytics = analytics_for_row(analytics_connection, row)
    finally:
        analytics_connection.close()
    record = notion_record(row, analytics=analytics)
    daily_page = find_or_create_daily(token, record)
    daily_page_id = daily_page.get("id")
    existing = query_notion_by_record_id(token, row["id"])
    properties = notion_detail_properties(record, daily_page_id)
    if existing:
        page_id = existing["id"]
        try:
            notion_api(
                token,
                "PATCH",
                f"/pages/{page_id}",
                {"properties": properties},
            )
        except NotionUnknownOutcome:
            # Re-read the original page. If the update committed despite a lost
            # response, verification below will close the transaction safely.
            pass
    else:
        try:
            created = notion_api(
                token,
                "POST",
                "/pages",
                {
                    "parent": {
                        "type": "data_source_id",
                        "data_source_id": NOTION_DETAIL_DATA_SOURCE_ID,
                    },
                    "properties": properties,
                },
            )
            page_id = created["id"]
        except NotionUnknownOutcome:
            reconciled = query_notion_by_record_id(token, row["id"])
            if not reconciled:
                raise
            page_id = reconciled["id"]

    page = notion_api(token, "GET", f"/pages/{page_id}")
    verify_notion_page(page, record)
    page_url = page.get("url")
    connection = connect(db_path)
    connection.execute(
        """
        UPDATE measurements
           SET sync_status = 'synced',
               notion_page_id = ?,
               notion_page_url = ?,
               synced_at = ?,
               sync_error = NULL,
               sync_attempts = COALESCE(sync_attempts, 0) + 1,
               last_sync_attempt_at = ?,
               sync_mode = 'direct-notion-api'
         WHERE id = ? AND accepted = 1
        """,
        (
            page_id,
            page_url,
            datetime.now().astimezone().isoformat(timespec="seconds"),
            datetime.now().astimezone().isoformat(timespec="seconds"),
            row["id"],
        ),
    )
    connection.commit()
    connection.close()
    return {"id": row["id"], "page_id": page_id, "page_url": page_url}


def sync_pending_direct(
    db_path: Path = DB_PATH,
    *,
    include_synced: bool = False,
    force_diet_refresh: bool = False,
) -> dict[str, Any]:
    token = notion_token()
    if not token or not notion_configuration_ready():
        result = {
            "configured": False,
            "examined": 0,
            "synced": 0,
            "failed": 0,
            "message": "Notion 直连尚未配置",
        }
        print(json.dumps({"event": "notion_sync", **result}, ensure_ascii=False))
        return result
    try:
        schema = ensure_notion_schema(token)
    except Exception as error:
        result = {
            "configured": True,
            "examined": 0,
            "synced": 0,
            "failed": 1,
            "message": f"Notion 分析字段迁移失败：{error}",
        }
        print(json.dumps({"event": "notion_sync", **result}, ensure_ascii=False))
        return result
    connection = connect(db_path)
    condition = "accepted = 1" if include_synced else "accepted = 1 AND sync_status = 'pending'"
    rows = connection.execute(
        f"SELECT * FROM measurements WHERE {condition} ORDER BY measured_at ASC"
    ).fetchall()
    connection.close()
    synced: list[dict[str, Any]] = []
    failed: list[dict[str, str]] = []
    for row in rows:
        try:
            synced.append(sync_one_to_notion(row, token, db_path))
        except Exception as error:
            message = f"{type(error).__name__}: {error}"
            mark_sync_failure(row["id"], message, db_path)
            failed.append({"id": row["id"], "error": message})
    try:
        diet = refresh_diet_if_due(
            token,
            db_path,
            force=force_diet_refresh,
            schema_checked=True,
            writeback=True,
        )
    except Exception as error:
        diet = {
            "refreshed": False,
            "failed": 1,
            "message": f"{type(error).__name__}: {error}",
        }
    result = {
        "configured": True,
        "examined": len(rows),
        "synced": len(synced),
        "failed": len(failed),
        "records": synced,
        "errors": failed,
        "schema": schema,
        "diet": diet,
    }
    print(json.dumps({"event": "notion_sync", **result}, ensure_ascii=False))
    return result


def notion_status() -> dict[str, Any]:
    token = notion_token()
    if not token or not notion_configuration_ready():
        result = {
            "configured": False,
            "token_present": token is not None,
            "data_sources_configured": notion_configuration_ready(),
            "detail_access": False,
            "daily_access": False,
            "analytics_schema_ready": False,
            "diet_source_fields_ready": False,
        }
        print(json.dumps(result, ensure_ascii=False))
        return result
    access: dict[str, Any] = {
        "configured": True,
        "token_present": True,
        "data_sources_configured": True,
    }
    schema_missing: dict[str, list[str]] = {}
    daily_names: set[str] = set()
    for name, label, data_source_id, number_names, text_names in (
        (
            "detail_access",
            "detail",
            NOTION_DETAIL_DATA_SOURCE_ID,
            NOTION_DETAIL_ANALYTICS_NUMBERS,
            NOTION_DETAIL_ANALYTICS_TEXT,
        ),
        (
            "daily_access",
            "daily",
            NOTION_DAILY_DATA_SOURCE_ID,
            NOTION_DAILY_ANALYTICS_NUMBERS,
            NOTION_DAILY_ANALYTICS_TEXT,
        ),
    ):
        try:
            source = notion_api(token, "GET", f"/data_sources/{data_source_id}")
            access[name] = True
            existing = set((source.get("properties") or {}).keys())
            if label == "daily":
                daily_names = existing
            required = set(number_names) | set(text_names)
            missing = sorted(required - existing)
            if missing:
                schema_missing[label] = missing
        except NotionAPIError as error:
            access[name] = False
            access[f"{name}_error"] = str(error)
    access["analytics_schema_ready"] = not schema_missing
    access["analytics_schema_missing"] = schema_missing
    if access.get("daily_access"):
        diet_source_missing = sorted(
            set(NOTION_DAILY_DIET_SOURCE_FIELDS) - daily_names
        )
    else:
        diet_source_missing = list(NOTION_DAILY_DIET_SOURCE_FIELDS)
    access["diet_source_fields_ready"] = not diet_source_missing
    access["diet_source_fields_missing"] = diet_source_missing
    print(json.dumps(access, ensure_ascii=False))
    return access


def pending_json(db_path: Path = DB_PATH) -> None:
    connection = connect(db_path)
    rows = connection.execute(
        """
        SELECT *
          FROM measurements
         WHERE accepted = 1 AND sync_status = 'pending'
         ORDER BY measured_at ASC
        """
    ).fetchall()
    print(
        json.dumps(
            [
                notion_record(row, analytics=analytics_for_row(connection, row))
                for row in rows
            ],
            ensure_ascii=False,
        )
    )
    connection.close()


def mark_synced(
    item_id: str,
    page_id: str | None,
    page_url: str | None,
    db_path: Path = DB_PATH,
) -> None:
    connection = connect(db_path)
    cursor = connection.execute(
        """
        UPDATE measurements
           SET sync_status = 'synced',
               notion_page_id = ?,
               notion_page_url = ?,
               synced_at = ?,
               sync_error = NULL,
               sync_mode = 'legacy-connector'
         WHERE id = ? AND accepted = 1
        """,
        (
            page_id,
            page_url,
            datetime.now().astimezone().isoformat(timespec="seconds"),
            item_id,
        ),
    )
    connection.commit()
    connection.close()
    if cursor.rowcount != 1:
        raise SystemExit(f"没有找到待同步测量：{item_id}")
    print(json.dumps({"event": "marked_synced", "id": item_id}, ensure_ascii=False))


def summary(db_path: Path = DB_PATH) -> None:
    connection = connect(db_path)
    row = connection.execute(
        """
        SELECT
            COUNT(*) AS total,
            SUM(accepted) AS accepted,
            SUM(CASE WHEN sync_status = 'pending' THEN 1 ELSE 0 END) AS pending,
            SUM(CASE WHEN sync_status = 'synced' THEN 1 ELSE 0 END) AS synced
        FROM measurements
        """
    ).fetchone()
    latest = connection.execute(
        """
        SELECT * FROM measurements
         WHERE accepted = 1
         ORDER BY measured_at DESC LIMIT 1
        """
    ).fetchone()
    latest_attempt = connection.execute(
        """
        SELECT * FROM measurements
         ORDER BY measured_at DESC, recorded_at DESC LIMIT 1
        """
    ).fetchone()
    result = dict(row)
    result["latest_attempt"] = (
        measurement_attempt_record(latest_attempt) if latest_attempt else None
    )
    result["latest"] = (
        notion_record(
            latest,
            include_local_detail=True,
            analytics=analytics_for_row(connection, latest),
        )
        if latest
        else None
    )
    model_ready, model_runtime = bodycomp_runtime_status()
    result["model_runtime_ready"] = model_ready
    result["model_runtime"] = model_runtime
    result["configuration_ready"], result["configuration_problems"] = (
        configuration_status()
    )
    result["notion_direct_configured"] = (
        notion_token() is not None and notion_configuration_ready()
    )
    result["notion_detail_url"] = str(NOTION_CONFIG.get("detail_url") or "")
    result["notion_daily_url"] = str(NOTION_CONFIG.get("daily_url") or "")
    result["analytics_version"] = ANALYTICS_VERSION
    result["diet_analytics_version"] = DIET_ANALYTICS_VERSION
    result["diet_analytics"] = diet_menu_snapshot(
        cached_value(connection, "diet_analytics")
    )
    last_error = connection.execute(
        """
        SELECT sync_error, last_sync_attempt_at
          FROM measurements
         WHERE sync_error IS NOT NULL AND sync_error != ''
         ORDER BY last_sync_attempt_at DESC
         LIMIT 1
        """
    ).fetchone()
    result["last_sync_error"] = last_error["sync_error"] if last_error else None
    result["last_sync_attempt_at"] = (
        last_error["last_sync_attempt_at"] if last_error else None
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    connection.close()


def run_collector(scan_timeout: int, db_path: Path = DB_PATH) -> None:
    require_configuration()
    if not CONNECTOR_PATH.exists():
        raise SystemExit(f"连接器不存在：{CONNECTOR_PATH}；请先运行 build.sh")

    stopping = False
    active_process: subprocess.Popen[str] | None = None

    def stop(_signum: int, _frame: Any) -> None:
        nonlocal stopping, active_process
        stopping = True
        if active_process is not None and active_process.poll() is None:
            try:
                active_process.terminate()
            except ProcessLookupError:
                pass

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    if notion_token() and notion_configuration_ready():
        sync_pending_direct(db_path)

    while not stopping:
        command = [
            str(CONNECTOR_PATH),
            "--mac",
            DEVICE_MAC,
            "--name",
            DEVICE_NAME,
            "--measure-only",
            "--exit-after-measurement",
            "--sex",
            str(PROFILE["sex"]),
            "--birth-year",
            str(PROFILE["birth_year"]),
            "--height",
            str(PROFILE["height_cm"]),
            "--weight",
            str(PROFILE["initial_weight_kg"]),
            "--timeout",
            str(scan_timeout),
        ]
        print(
            json.dumps(
                {"event": "collector_start", "scan_timeout": scan_timeout},
                ensure_ascii=False,
            ),
            flush=True,
        )
        process = subprocess.Popen(
            command,
            cwd=BASE_DIR,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        active_process = process
        assert process.stdout is not None
        for line in process.stdout:
            print(line, end="", flush=True)
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if event.get("event") == "measurement":
                stored = ingest(event, db_path)
                if (
                    stored["accepted"]
                    and stored["inserted"]
                    and notion_token()
                    and notion_configuration_ready()
                ):
                    sync_pending_direct(db_path, force_diet_refresh=True)
            if stopping:
                process.terminate()
                break
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        active_process = None
        if notion_token() and notion_configuration_ready():
            try:
                token = notion_token()
                if token:
                    diet_status = refresh_diet_if_due(token, db_path)
                    if diet_status.get("refreshed"):
                        print(
                            json.dumps(
                                {"event": "diet_refresh", **diet_status},
                                ensure_ascii=False,
                            ),
                            flush=True,
                        )
            except Exception as error:
                print(
                    json.dumps(
                        {
                            "event": "diet_refresh",
                            "refreshed": False,
                            "failed": 1,
                            "message": f"{type(error).__name__}: {error}",
                        },
                        ensure_ascii=False,
                    ),
                    flush=True,
                )
        if not stopping:
            # Let the scale finish its display cycle before scanning again.
            time.sleep(20 if process.returncode == 0 else 8)


def run_connector_once(
    *,
    measure_only: bool,
    scan_timeout: int,
    db_path: Path = DB_PATH,
) -> int:
    require_configuration()
    if not CONNECTOR_PATH.exists():
        raise SystemExit(f"连接器不存在：{CONNECTOR_PATH}；请先运行 build.sh")
    command = [
        str(CONNECTOR_PATH),
        "--mac",
        DEVICE_MAC,
        "--name",
        DEVICE_NAME,
        "--sex",
        str(PROFILE["sex"]),
        "--birth-year",
        str(PROFILE["birth_year"]),
        "--height",
        str(PROFILE["height_cm"]),
        "--weight",
        str(PROFILE["initial_weight_kg"]),
        "--timeout",
        str(scan_timeout),
    ]
    if measure_only:
        command.extend(["--measure-only", "--exit-after-measurement"])
    process = subprocess.Popen(
        command,
        cwd=BASE_DIR,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    assert process.stdout is not None
    for line in process.stdout:
        print(line, end="", flush=True)
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if measure_only and event.get("event") == "measurement":
            stored = ingest(event, db_path)
            if (
                stored["accepted"]
                and stored["inserted"]
                and notion_token()
                and notion_configuration_ready()
            ):
                sync_pending_direct(db_path, force_diet_refresh=True)
    return process.wait()


def load_event(source: str) -> dict[str, Any]:
    if source == "-":
        return json.load(sys.stdin)
    with Path(source).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="达哥的私人黑诊所本地采集组件")
    parser.add_argument("--db", type=Path, default=DB_PATH)
    parser.add_argument("--run", action="store_true", help="常驻扫描并采集")
    parser.add_argument("--scan-timeout", type=int, default=300)
    parser.add_argument("--measure-once", action="store_true", help="执行一次完整测量")
    parser.add_argument(
        "--setup-scale",
        action="store_true",
        help="恢复出厂后创建本地绑定并写入档案",
    )
    parser.add_argument("--ingest-json", metavar="FILE", help="导入 JSON 事件，- 表示 stdin")
    parser.add_argument("--pending-json", action="store_true", help="输出待同步 Notion 记录")
    parser.add_argument("--summary", action="store_true", help="输出本地状态摘要")
    parser.add_argument("--backfill-model", action="store_true", help="补算设备模型指标")
    parser.add_argument("--sync-now", action="store_true", help="由本组件立即直连 Notion")
    parser.add_argument(
        "--refresh-diet",
        action="store_true",
        help="读取每日饮食、更新联合分析并回读核验",
    )
    parser.add_argument(
        "--refresh-diet-local",
        action="store_true",
        help="只读刷新本地饮食训练预览，不修改 Notion",
    )
    parser.add_argument(
        "--resync-all",
        action="store_true",
        help="与 --sync-now 同用：按记录ID回写全部历史测量",
    )
    parser.add_argument("--notion-status", action="store_true", help="检查 Notion 直连权限")
    parser.add_argument(
        "--ensure-notion-schema",
        action="store_true",
        help="只新增缺少的个人分析 Notion 字段",
    )
    parser.add_argument("--mark-synced", metavar="ID")
    parser.add_argument("--notion-page-id")
    parser.add_argument("--notion-page-url")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.ingest_json:
        ingest(load_event(args.ingest_json), args.db)
    elif args.measure_once:
        return run_connector_once(
            measure_only=True,
            scan_timeout=args.scan_timeout,
            db_path=args.db,
        )
    elif args.setup_scale:
        return run_connector_once(
            measure_only=False,
            scan_timeout=args.scan_timeout,
            db_path=args.db,
        )
    elif args.pending_json:
        pending_json(args.db)
    elif args.summary:
        summary(args.db)
    elif args.backfill_model:
        result = backfill_models(args.db)
        if result["failed"]:
            return 1
    elif args.notion_status:
        result = notion_status()
        if not (
            result.get("configured")
            and result.get("detail_access")
            and result.get("daily_access")
            and result.get("diet_source_fields_ready")
        ):
            return 2
    elif args.ensure_notion_schema:
        token = notion_token()
        if not token or not notion_configuration_ready():
            print(
                json.dumps(
                    {
                        "event": "notion_schema",
                        "configured": False,
                    },
                    ensure_ascii=False,
                )
            )
            return 2
        result = ensure_notion_schema(token)
        print(
            json.dumps(
                {"event": "notion_schema", "configured": True, **result},
                ensure_ascii=False,
            )
        )
    elif args.refresh_diet or args.refresh_diet_local:
        token = notion_token()
        if not token or not notion_configuration_ready():
            print(
                json.dumps(
                    {
                        "event": "diet_refresh",
                        "configured": False,
                    },
                    ensure_ascii=False,
                )
            )
            return 2
        try:
            analysis = refresh_diet_context(
                token,
                args.db,
                writeback=not args.refresh_diet_local,
            )
            result = diet_refresh_status(analysis)
            result["mode"] = (
                "read_only_cache" if args.refresh_diet_local else "verified_writeback"
            )
        except Exception as error:
            result = {
                "refreshed": False,
                "failed": 1,
                "message": f"{type(error).__name__}: {error}",
            }
        print(
            json.dumps(
                {"event": "diet_refresh", "configured": True, **result},
                ensure_ascii=False,
            )
        )
        if result.get("failed"):
            return 2
    elif args.sync_now:
        result = sync_pending_direct(
            args.db,
            include_synced=args.resync_all,
            force_diet_refresh=True,
        )
        if (
            not result.get("configured")
            or result.get("failed")
            or (result.get("diet") or {}).get("failed")
        ):
            return 2
    elif args.mark_synced:
        mark_synced(
            args.mark_synced,
            args.notion_page_id,
            args.notion_page_url,
            args.db,
        )
    else:
        run_collector(args.scan_timeout, args.db)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
