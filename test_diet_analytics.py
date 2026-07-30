import unittest
from datetime import date, timedelta

from diet_analytics import (
    analyze_diet_and_body,
    objective_training_text,
    select_daily_records,
)


def diet_record(
    day: date,
    *,
    calories: float,
    protein: float,
    training: str = "",
) -> dict:
    return {
        "date": day.isoformat(),
        "page_id": f"page-{day}",
        "calories_low": calories - 100,
        "calories_high": calories + 100,
        "protein_low_g": protein - 10,
        "protein_high_g": protein + 10,
        "breakfast_logged": True,
        "lunch_logged": True,
        "dinner_logged": True,
        "snack_logged": False,
        "breakfast_text": "鸡蛋、酸奶",
        "lunch_text": "牛肉、米饭、蔬菜",
        "dinner_text": "鱼和蔬菜",
        "snack_text": "",
        "training_text": training,
        "training_logged": bool(training),
        "sleep_logged": False,
        "weight_kg": 75.0,
    }


class DietAnalyticsTests(unittest.TestCase):
    def test_duplicate_date_keeps_most_complete_record(self):
        day = date(2026, 1, 10)
        incomplete = {
            "date": day.isoformat(),
            "page_id": "draft",
            "breakfast_logged": True,
        }
        complete = diet_record(day, calories=2000, protein=150)
        selected, duplicates = select_daily_records([incomplete, complete])
        self.assertEqual(selected[0]["page_id"], complete["page_id"])
        self.assertEqual(duplicates[day.isoformat()], 1)

    def test_current_incomplete_day_is_excluded_from_rolling_mean(self):
        today = date(2026, 1, 10)
        yesterday = diet_record(today - timedelta(days=1), calories=2000, protein=150)
        current = diet_record(today, calories=1000, protein=80)
        current["dinner_logged"] = False
        result = analyze_diet_and_body(
            [yesterday, current],
            [],
            fallback_weight_kg=75,
            today=today,
        )
        self.assertFalse(result["latest"]["is_finalized"])
        self.assertEqual(
            result["rolling"]["seven_day"]["calories_mid_kcal"],
            2000,
        )
        self.assertIn("尚未完成", result["notes"][0])

    def test_fourteen_lag_pairs_enable_joint_analysis(self):
        start = date(2026, 1, 1)
        diets = []
        bodies = []
        weight = 75.0
        for offset in range(16):
            day = start + timedelta(days=offset)
            calories = 1700 + offset * 40
            diets.append(diet_record(day, calories=calories, protein=140))
            if offset:
                weight += (calories - 1900) / 10000
            bodies.append(
                {
                    "date": day.isoformat(),
                    "weight_kg": weight,
                    "fat_free_mass_kg": 62 + offset * 0.01,
                }
            )
        result = analyze_diet_and_body(
            diets,
            bodies,
            fallback_weight_kg=75,
            today=start + timedelta(days=20),
        )
        pairing = result["body_pairing"]
        self.assertGreaterEqual(pairing["lag_pair_count"], 14)
        self.assertEqual(pairing["status"], "饮食-身体相关性可观察")
        self.assertIsNotNone(pairing["calorie_to_next_weight_correlation"])

    def test_recent_records_include_source_text_and_latest_training(self):
        today = date(2026, 1, 10)
        previous = diet_record(
            today - timedelta(days=1),
            calories=2000,
            protein=150,
            training="  深蹲 5×5\n卧推 5×5  ",
        )
        current = diet_record(
            today,
            calories=1900,
            protein=145,
            training="计划快走 60 分钟；健身房未进行",
        )
        current["dinner_logged"] = False
        current["dinner_text"] = ""

        result = analyze_diet_and_body(
            [previous, current],
            [],
            fallback_weight_kg=75,
            today=today,
        )

        self.assertEqual(result["latest"]["breakfast"], "鸡蛋、酸奶")
        self.assertIsNone(result["latest"]["training"])
        self.assertEqual(
            result["latest_training"]["training"],
            "深蹲 5×5；卧推 5×5",
        )
        self.assertEqual(result["recent_records"][0]["date"], today.isoformat())
        self.assertFalse(result["recent_records"][0]["training_logged"])
        self.assertEqual(
            result["recent_records"][1]["training"],
            "深蹲 5×5；卧推 5×5",
        )
        self.assertEqual(result["rolling"]["seven_day"]["training_days"], 1)

    def test_objective_training_text_removes_plans_no_shows_and_commentary(self):
        raw = (
            "完成深蹲 80kg × 5次 × 5组；"
            "划船 60kg 4组；"
            "计划明天跑 5km；"
            "健身房未进行；"
            "训练后感觉不错"
        )

        filtered = objective_training_text(raw)

        self.assertEqual(
            filtered,
            "完成深蹲 80kg × 5次 × 5组；划船 60kg 4组",
        )
        self.assertIsNone(objective_training_text("计划快走 60分钟"))
        self.assertIsNone(objective_training_text("主动休息，无训练"))


if __name__ == "__main__":
    unittest.main()
