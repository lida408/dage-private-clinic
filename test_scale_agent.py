#!/usr/bin/env python3

import io
import json
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import scale_agent


class ScaleAgentTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "scale.sqlite3"
        with (scale_agent.BASE_DIR / "samples/stable-measurement.json").open(
            encoding="utf-8"
        ) as handle:
            self.stable = json.load(handle)
        with (scale_agent.BASE_DIR / "samples/transient-measurement.json").open(
            encoding="utf-8"
        ) as handle:
            self.transient = json.load(handle)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def rows(self) -> list[sqlite3.Row]:
        connection = scale_agent.connect(self.db_path)
        rows = connection.execute(
            "SELECT * FROM measurements ORDER BY measured_at"
        ).fetchall()
        connection.close()
        return rows

    def test_complete_packet_is_accepted_and_deduplicated(self) -> None:
        first = scale_agent.ingest(self.stable, self.db_path)
        second = scale_agent.ingest(self.stable, self.db_path)

        self.assertTrue(first["accepted"])
        self.assertTrue(first["inserted"])
        self.assertFalse(second["inserted"])
        rows = self.rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["sync_status"], "pending")
        self.assertAlmostEqual(rows[0]["low_whole_body_ohm"], 511.0)
        self.assertAlmostEqual(rows[0]["high_whole_body_ohm"], 451.0)

    def test_transient_packet_is_rejected(self) -> None:
        result = scale_agent.ingest(self.transient, self.db_path)

        self.assertFalse(result["accepted"])
        self.assertIn("not_complete_dual_frequency_packet", result["reasons"])
        self.assertIn("weight_far_from_recent_profile", result["reasons"])
        rows = self.rows()
        self.assertEqual(rows[0]["sync_status"], "rejected")

    def test_summary_separates_latest_attempt_from_latest_valid_measurement(self) -> None:
        scale_agent.ingest(self.stable, self.db_path)
        rejected = dict(self.transient)
        rejected["timestamp"] = "2026-01-16T07:29:00"
        scale_agent.ingest(rejected, self.db_path)
        output = io.StringIO()

        with patch.object(
            scale_agent,
            "bodycomp_runtime_status",
            return_value=(False, "test"),
        ), patch.object(
            scale_agent,
            "configuration_status",
            return_value=(True, []),
        ), patch.object(
            scale_agent,
            "notion_token",
            return_value=None,
        ), redirect_stdout(output):
            scale_agent.summary(self.db_path)

        payload = json.loads(output.getvalue())
        self.assertEqual(
            payload["latest"]["measured_at"],
            "2026-01-15T07:30:00+08:00",
        )
        self.assertFalse(payload["latest_attempt"]["accepted"])
        self.assertEqual(
            payload["latest_attempt"]["measured_at"],
            "2026-01-16T07:29:00+08:00",
        )
        self.assertIn(
            "not_complete_dual_frequency_packet",
            payload["latest_attempt"]["reasons"],
        )
        self.assertNotIn("weight_kg", payload["latest_attempt"])

    def test_mark_synced_requires_an_accepted_record(self) -> None:
        result = scale_agent.ingest(self.stable, self.db_path)
        scale_agent.mark_synced(
            result["id"],
            "notion-page-id",
            "https://app.notion.com/p/notion-page-id",
            self.db_path,
        )

        row = self.rows()[0]
        self.assertEqual(row["sync_status"], "synced")
        self.assertEqual(row["notion_page_id"], "notion-page-id")

    def test_local_summary_contains_all_impedance_detail(self) -> None:
        scale_agent.ingest(self.stable, self.db_path)
        row = self.rows()[0]
        record = scale_agent.notion_record(row, include_local_detail=True)

        self.assertEqual(len(record["low_frequency_impedance_ohm"]), 6)
        self.assertEqual(len(record["high_frequency_impedance_ohm"]), 6)
        self.assertAlmostEqual(
            record["low_frequency_impedance_ohm"]["left_foot_to_right_foot"],
            460.0,
        )
        self.assertAlmostEqual(
            record["high_frequency_impedance_ohm"]["right_hand_to_right_foot"],
            452.0,
        )
        self.assertIn("trunk_ohm", record["low_frequency_segments"])
        self.assertIn("trunk_ohm", record["high_frequency_segments"])

    def test_notion_properties_include_overall_and_segment_model_values(self) -> None:
        record = {
            "id": "measurement-id",
            "title": "2026-01-15 07:30 · 70.00 kg",
            "measured_at": "2026-01-15T07:30:00+08:00",
            "date": "2026-01-15",
            "weight_kg": 70.0,
            "scale_body_fat_percent": 18.0,
            "fat_mass_kg": 12.6,
            "fat_free_mass_kg": 57.4,
            "heart_rate_bpm": 72,
            "low_whole_body_ohm": 511.0,
            "high_whole_body_ohm": 451.0,
            "quality": "高",
            "algorithm_version": scale_agent.ALGORITHM_VERSION,
            "source": "Mac直连",
            "vendor_model": {
                "body_type_label": "标准型",
                "body_shape_label": "倒三角型",
                "metrics": {
                    "bmi": 21.6,
                    "body_fat_percent": 18.0,
                    "fat_mass_kg": 12.6,
                    "fat_free_mass_kg": 57.4,
                    "skeletal_muscle_mass_kg": 30.5,
                    "left_arm_muscle_mass_kg": 3.4,
                    "left_arm_fat_mass_kg": 0.4,
                },
                "flags": {
                    "basal_metabolic_rate_kcal": 1600,
                    "visceral_fat_display_level": 7,
                    "score": 88,
                    "body_age": 35,
                },
            },
        }

        properties = scale_agent.notion_detail_properties(record, "daily-page")

        self.assertEqual(properties["每日记录"]["relation"][0]["id"], "daily-page")
        self.assertAlmostEqual(properties["BMI"]["number"], 21.6)
        self.assertAlmostEqual(properties["骨骼肌量kg"]["number"], 30.5)
        self.assertAlmostEqual(properties["左臂肌肉kg"]["number"], 3.4)
        self.assertAlmostEqual(properties["左臂脂肪kg"]["number"], 0.4)
        self.assertEqual(properties["身体年龄"]["number"], 35.0)
        self.assertEqual(
            properties["身体类型"]["rich_text"][0]["text"]["content"],
            "标准型",
        )

    def test_notion_readback_requires_model_bmi(self) -> None:
        record = {
            "id": "measurement-id",
            "weight_kg": 70.0,
            "scale_body_fat_percent": 18.0,
            "algorithm_version": scale_agent.ALGORITHM_VERSION,
            "vendor_model": {"metrics": {"bmi": 21.6}},
        }
        page = {
            "properties": {
                "记录ID": {"rich_text": [{"plain_text": "measurement-id"}]},
                "体重kg": {"number": 70.0},
                "秤体脂率%": {"number": 18.0},
                "算法版本": {
                    "rich_text": [{"plain_text": scale_agent.ALGORITHM_VERSION}]
                },
                "BMI": {"number": 21.6},
            }
        }

        scale_agent.verify_notion_page(page, record)
        page["properties"]["BMI"]["number"] = 22.0
        with self.assertRaises(scale_agent.NotionAPIError):
            scale_agent.verify_notion_page(page, record)

    def test_notion_properties_include_personal_analytics(self) -> None:
        record = {
            "id": "measurement-id",
            "title": "2026-01-15 07:30 · 70.00 kg",
            "measured_at": "2026-01-15T07:30:00+08:00",
            "date": "2026-01-15",
            "weight_kg": 70.0,
            "scale_body_fat_percent": 18.0,
            "fat_mass_kg": 12.6,
            "fat_free_mass_kg": 57.4,
            "quality": "高",
            "algorithm_version": scale_agent.ALGORITHM_VERSION,
            "source": "Mac直连",
            "personal_analytics": {
                "version": scale_agent.ANALYTICS_VERSION,
                "quality": {"score": 96},
                "structure": {
                    "fmi_kg_m2": 3.89,
                    "ffmi_kg_m2": 17.72,
                    "asmi_kg_m2": 7.9,
                    "target_weight_kg_by_body_fat_percent": {"15": 67.53},
                },
                "balance": {"arm_muscle_percent": -3.4, "status": "接近"},
                "trend": {
                    "trusted_weight_kg": 70.0,
                    "baseline_status": "建立基线",
                },
                "hydration": {
                    "dual_frequency_ratio": 1.129,
                    "status": "建立个人双频基线",
                },
                "recovery": {"score": None, "status": "建立基线"},
                "fingerprint": {"similarity_score": None},
                "recomposition": {"status": "样本不足"},
                "change_explanation": "继续积累",
                "alerts": [],
            },
        }

        properties = scale_agent.notion_detail_properties(record, None)

        self.assertEqual(properties["技术质量分"]["number"], 96.0)
        self.assertAlmostEqual(properties["可信体重kg"]["number"], 70.0)
        self.assertAlmostEqual(properties["FMIkg/m²"]["number"], 3.89)
        self.assertAlmostEqual(properties["目标体重15%kg"]["number"], 67.53)
        self.assertEqual(
            properties["个人基线状态"]["rich_text"][0]["text"]["content"],
            "建立基线",
        )

    def test_daily_page_parser_reads_nutrition_meals_and_training(self) -> None:
        page = {
            "id": "daily-page",
            "url": "https://example.invalid/daily-page",
            "last_edited_time": "2026-01-15T12:00:00.000Z",
            "properties": {
                "日期": {"date": {"start": "2026-01-15"}},
                "估算热量下限": {"number": 1800},
                "估算热量上限": {"number": 2000},
                "估算蛋白质下限g": {"number": 130},
                "估算蛋白质上限g": {"number": 150},
                "体重kg": {"number": 75},
                "去脂体重kg": {"number": 62},
                "骨骼肌量kg": {"number": 34},
                "早餐": {"rich_text": [{"plain_text": "synthetic breakfast"}]},
                "午餐": {"rich_text": [{"plain_text": "synthetic lunch"}]},
                "晚餐": {"rich_text": []},
                "加餐": {"rich_text": []},
                "训练": {
                    "rich_text": [
                        {"plain_text": "完成深蹲 80kg × 5次 × 5组"}
                    ]
                },
                "睡眠": {"rich_text": []},
            },
        }

        record = scale_agent.notion_daily_page_record(page)

        self.assertEqual(record["date"], "2026-01-15")
        self.assertEqual(record["calories_low"], 1800)
        self.assertEqual(record["protein_high_g"], 150)
        self.assertEqual(record["fat_free_mass_kg"], 62)
        self.assertTrue(record["breakfast_logged"])
        self.assertFalse(record["dinner_logged"])
        self.assertTrue(record["training_logged"])
        self.assertEqual(record["breakfast_text"], "synthetic breakfast")
        self.assertEqual(record["training_text"], "完成深蹲 80kg × 5次 × 5组")
        self.assertNotIn("sleep_text", record)

    def test_daily_page_parser_does_not_count_training_plans(self) -> None:
        page = {
            "properties": {
                "日期": {"date": {"start": "2026-01-15"}},
                "训练": {
                    "rich_text": [
                        {"plain_text": "计划快走 60分钟；健身房未进行"}
                    ]
                },
            }
        }

        record = scale_agent.notion_daily_page_record(page)

        self.assertEqual(record["training_text"], "计划快走 60分钟；健身房未进行")
        self.assertFalse(record["training_logged"])

    def test_local_body_days_override_historic_notion_values(self) -> None:
        notion = [
            {
                "date": "2026-01-15",
                "page_id": "daily-page",
                "weight_kg": 75,
                "fat_free_mass_kg": 60,
                "skeletal_muscle_mass_kg": 32,
            }
        ]
        local = [
            {
                "date": "2026-01-15",
                "weight_kg": 74.8,
                "fat_free_mass_kg": 61.2,
                "skeletal_muscle_mass_kg": 33.1,
            }
        ]

        merged = scale_agent.merge_body_days(notion, local)

        self.assertEqual(len(merged), 1)
        self.assertAlmostEqual(merged[0]["weight_kg"], 74.8)
        self.assertAlmostEqual(merged[0]["fat_free_mass_kg"], 61.2)

    def test_diet_properties_are_additive_and_never_stringify_none(self) -> None:
        day = {
            "date": "2026-01-15",
            "is_finalized": False,
            "baseline_status": "建立饮食基线",
            "record_completeness": 50,
            "calories_mid_kcal": None,
            "protein_mid_g": None,
            "protein_g_per_kg": None,
            "paired_day_count": 0,
            "rolling_7": {"calories_mid_kcal": None, "protein_mid_g": None},
        }
        overall = {
            "latest": {"date": "2026-01-15"},
            "body_pairing": {"explanation": None},
        }

        properties = scale_agent.diet_notion_properties(day, overall)

        self.assertEqual(
            properties["饮食身体联合分析"]["rich_text"][0]["text"]["content"],
            "联合样本积累中",
        )
        self.assertNotIn("热量中值kcal", properties)
        self.assertEqual(properties["饮食身体配对天数"]["number"], 0)
        self.assertTrue(
            set(properties).issubset(
                set(scale_agent.NOTION_DAILY_ANALYTICS_NUMBERS)
                | set(scale_agent.NOTION_DAILY_ANALYTICS_TEXT)
            )
        )

    def test_diet_menu_snapshot_removes_page_identifiers(self) -> None:
        analysis = {
            "version": "synthetic",
            "day_count": 1,
            "daily": [
                {
                    "date": "2026-01-15",
                    "page_id": "private-page-id",
                    "page_url": "https://example.invalid/private",
                }
            ],
            "duplicate_dates": ["2026-01-15"],
            "latest": {
                "date": "2026-01-15",
                "breakfast": "synthetic breakfast",
                "page_id": "private-latest-id",
            },
            "latest_training": {
                "date": "2026-01-15",
                "training": "完成深蹲 80kg × 5次 × 5组",
                "page_url": "https://example.invalid/latest-training",
            },
            "recent_records": [
                {
                    "date": "2026-01-15",
                    "training": "完成深蹲 80kg × 5次 × 5组",
                    "page_id": "private-recent-id",
                }
            ],
            "notion_writeback": {
                "examined": 1,
                "updated": 1,
                "failed": 0,
                "errors": [{"date": "2026-01-15", "error": "synthetic"}],
            },
        }

        snapshot = scale_agent.diet_menu_snapshot(analysis)

        self.assertIsNotNone(snapshot)
        encoded = json.dumps(snapshot, ensure_ascii=False)
        self.assertNotIn("private-page-id", encoded)
        self.assertNotIn("private-latest-id", encoded)
        self.assertNotIn("private-recent-id", encoded)
        self.assertNotIn("page_url", encoded)
        self.assertNotIn("errors", encoded)
        self.assertIn("完成深蹲", encoded)
        self.assertEqual(snapshot["notion_writeback"]["updated"], 1)

    def test_read_only_diet_refresh_never_runs_schema_or_page_writeback(self) -> None:
        page = {
            "id": "daily-page",
            "url": "https://example.invalid/daily-page",
            "last_edited_time": "2026-01-15T12:00:00.000Z",
            "properties": {
                "日期": {"date": {"start": "2026-01-15"}},
                "估算热量下限": {"number": 1800},
                "估算热量上限": {"number": 2000},
                "估算蛋白质下限g": {"number": 130},
                "估算蛋白质上限g": {"number": 150},
                "早餐": {"rich_text": [{"plain_text": "synthetic breakfast"}]},
                "午餐": {"rich_text": [{"plain_text": "synthetic lunch"}]},
                "晚餐": {"rich_text": [{"plain_text": "synthetic dinner"}]},
                "加餐": {"rich_text": []},
                "训练": {
                    "rich_text": [
                        {"plain_text": "完成深蹲 80kg × 5次 × 5组"}
                    ]
                },
                "睡眠": {"rich_text": []},
            },
        }
        with patch.object(scale_agent, "ensure_notion_schema") as ensure_schema, patch.object(
            scale_agent, "require_diet_source_schema"
        ) as require_source, patch.object(
            scale_agent, "query_all_notion_daily_pages", return_value=[page]
        ):
            analysis = scale_agent.refresh_diet_context(
                "synthetic-token",
                self.db_path,
                writeback=False,
            )

        ensure_schema.assert_not_called()
        require_source.assert_called_once_with("synthetic-token")
        self.assertTrue(analysis["notion_writeback"]["skipped"])
        cached = scale_agent.connect(self.db_path)
        try:
            value = scale_agent.cached_value(cached, "diet_analytics")
        finally:
            cached.close()
        self.assertEqual(
            value["latest_training"]["training"],
            "完成深蹲 80kg × 5次 × 5组",
        )


if __name__ == "__main__":
    unittest.main()
