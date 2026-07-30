#!/usr/bin/env python3

import unittest
from datetime import datetime, timedelta, timezone

import body_analytics


class BodyAnalyticsTests(unittest.TestCase):
    def record(
        self,
        index: int,
        *,
        ratio_shift: float = 0.0,
    ) -> dict:
        measured_at = datetime(2026, 1, 1, 7, 0, tzinfo=timezone.utc) + timedelta(
            days=index
        )
        weight = 80.0 - index * 0.10
        body_fat = 20.0 - index * 0.09
        fat_mass = weight * body_fat / 100.0
        fat_free = weight - fat_mass
        low_whole = 520.0 * (1.0 + ratio_shift)
        high_whole = 460.0
        return {
            "id": f"measurement-{index}",
            "measured_at": measured_at.isoformat(),
            "weight_kg": weight,
            "scale_body_fat_percent": body_fat,
            "fat_mass_kg": fat_mass,
            "fat_free_mass_kg": fat_free,
            "heart_rate_bpm": 62 + (index % 2),
            "low_whole_body_ohm": low_whole,
            "high_whole_body_ohm": high_whole,
            "low_frequency_impedance_raw": [
                4500,
                5000,
                5160,
                5200,
                5140,
                5180,
            ],
            "high_frequency_impedance_raw": [
                4050,
                4200,
                4550,
                4590,
                4540,
                4580,
            ],
            "low_frequency_segments": {
                "left_arm_ohm": 260,
                "right_arm_ohm": 258,
                "left_leg_ohm": 220,
                "right_leg_ohm": 222,
                "trunk_ohm": 42,
            },
            "high_frequency_segments": {
                "left_arm_ohm": 215,
                "right_arm_ohm": 213,
                "left_leg_ohm": 200,
                "right_leg_ohm": 202,
                "trunk_ohm": 41,
            },
            "vendor_model": {
                "metrics": {
                    "body_fat_percent": body_fat,
                    "fat_mass_kg": fat_mass,
                    "fat_free_mass_kg": fat_free,
                    "skeletal_muscle_mass_kg": 35.0 + index * 0.01,
                    "skeletal_muscle_index_kg_m2": 8.4,
                    "left_arm_muscle_mass_kg": 3.8,
                    "right_arm_muscle_mass_kg": 3.9,
                    "left_leg_muscle_mass_kg": 9.8,
                    "right_leg_muscle_mass_kg": 9.7,
                    "left_arm_fat_mass_kg": 0.4,
                    "right_arm_fat_mass_kg": 0.39,
                    "left_leg_fat_mass_kg": 2.0,
                    "right_leg_fat_mass_kg": 1.95,
                    "trunk_fat_mass_kg": 8.0,
                },
                "flags": {},
            },
        }

    def test_longitudinal_analysis_builds_personal_baseline(self) -> None:
        records = [self.record(index) for index in range(14)]
        result = body_analytics.analyze_measurements(
            records,
            {"height_cm": 180},
        )

        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(result["version"], body_analytics.ANALYTICS_VERSION)
        self.assertEqual(result["trend"]["day_count"], 14)
        self.assertEqual(result["trend"]["baseline_status"], "个人趋势可用")
        self.assertLess(result["trend"]["weight_slope_kg_week"], 0)
        self.assertLess(result["trend"]["fat_mass_slope_kg_week"], 0)
        self.assertIn("脂肪下降", result["recomposition"]["status"])
        self.assertEqual(result["hydration"]["status"], "接近个人水分/接触基线")
        self.assertGreaterEqual(result["quality"]["score"], 85)
        self.assertAlmostEqual(result["structure"]["asmi_kg_m2"], 8.4)
        self.assertIn("15", result["structure"]["target_weight_kg_by_body_fat_percent"])

    def test_large_dual_frequency_shift_creates_remeasure_alert(self) -> None:
        records = [self.record(index) for index in range(14)]
        records.append(self.record(14, ratio_shift=0.12))
        result = body_analytics.analyze_measurements(
            records,
            {"height_cm": 180},
        )

        assert result is not None
        self.assertGreaterEqual(result["hydration"]["disturbance_score"], 65)
        self.assertTrue(
            any("双频阻抗" in alert for alert in result["alerts"])
        )

    def test_single_day_stays_in_baseline_mode(self) -> None:
        records = [self.record(0)]
        duplicate = self.record(0)
        duplicate["measured_at"] = "2026-01-01T09:00:00+00:00"
        duplicate["weight_kg"] = 79.95
        records.append(duplicate)
        result = body_analytics.analyze_measurements(
            records,
            {"height_cm": 180},
        )

        assert result is not None
        self.assertEqual(result["trend"]["day_count"], 1)
        self.assertEqual(result["trend"]["baseline_status"], "建立基线")
        self.assertIsNone(result["hydration"]["disturbance_score"])
        self.assertIsNone(result["recovery"]["score"])


if __name__ == "__main__":
    unittest.main()
