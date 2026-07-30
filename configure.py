#!/usr/bin/env python3
"""Create the local, git-ignored Huawei Scale configuration."""

from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path
from typing import Any


BASE_DIR = Path(__file__).resolve().parent
DEFAULT_OUTPUT = BASE_DIR / "config.json"
EXAMPLE = BASE_DIR / "config.example.json"


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description="配置华为体脂秤 Mac 连接器")
    result.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    result.add_argument("--device-mac", required=True)
    result.add_argument("--device-name", default="HUAWEI Scale 3 Pro")
    result.add_argument("--sex", choices=("male", "female"), required=True)
    result.add_argument("--birth-year", type=int, required=True)
    result.add_argument("--height", type=float, required=True)
    result.add_argument("--weight", type=float, required=True)
    result.add_argument("--notion-detail-data-source-id", default=None)
    result.add_argument("--notion-daily-data-source-id", default=None)
    result.add_argument("--notion-detail-url", default=None)
    result.add_argument("--notion-daily-url", default=None)
    return result


def existing_config(path: Path) -> dict[str, Any]:
    source = path if path.exists() else EXAMPLE
    if source.exists():
        loaded = json.loads(source.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            return loaded
    return {"device": {}, "profile": {}, "notion": {}}


def validate(arguments: argparse.Namespace) -> str:
    mac = arguments.device_mac.strip().upper()
    if not re.fullmatch(r"(?:[0-9A-F]{2}:){5}[0-9A-F]{2}", mac):
        raise SystemExit("设备 MAC 格式应为 AA:BB:CC:DD:EE:FF")
    current_year = __import__("datetime").datetime.now().year
    if not current_year - 120 <= arguments.birth_year <= current_year - 5:
        raise SystemExit("出生年份超出合理范围")
    if not 80 <= arguments.height <= 250:
        raise SystemExit("身高应在 80–250 cm")
    if not 30 <= arguments.weight <= 300:
        raise SystemExit("初始体重应在 30–300 kg")
    return mac


def main() -> int:
    arguments = parser().parse_args()
    mac = validate(arguments)
    output = arguments.output.expanduser().resolve()
    config = existing_config(output)
    config.setdefault("device", {})
    config.setdefault("profile", {})
    config.setdefault("notion", {})
    config["device"].update(
        {
            "mac": mac,
            "name": arguments.device_name.strip() or "HUAWEI Scale 3 Pro",
        }
    )
    config["profile"].update(
        {
            "sex": arguments.sex,
            "birth_year": arguments.birth_year,
            "height_cm": arguments.height,
            "initial_weight_kg": arguments.weight,
        }
    )
    notion_updates = {
        "detail_data_source_id": arguments.notion_detail_data_source_id,
        "daily_data_source_id": arguments.notion_daily_data_source_id,
        "detail_url": arguments.notion_detail_url,
        "daily_url": arguments.notion_daily_url,
    }
    for key, value in notion_updates.items():
        if value is not None:
            config["notion"][key] = value.strip()
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(config, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    os.chmod(temporary, 0o600)
    temporary.replace(output)
    print(f"配置已保存：{output}")
    print("个人资料和 Notion 标识仅保存在 git 忽略的 config.json。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
