from django.test import TestCase
from .risk_engine import checkpoint_risk, recommend_route


class RiskEngineTests(TestCase):
    def test_wind_and_load_weight_escalation(self):
        self.assertEqual(checkpoint_risk(55.0, 0.0, 0.0, 20000), "No Travel")
        self.assertEqual(checkpoint_risk(48.0, 0.0, 0.0, 35000), "No Travel")
        self.assertEqual(checkpoint_risk(48.0, 0.0, 0.0, 25000), "Severe")
        self.assertEqual(checkpoint_risk(38.0, 0.0, 0.0, 45000), "Severe")
        self.assertEqual(checkpoint_risk(38.0, 0.0, 0.0, 30000), "High")

    def test_rain_and_snow_thresholds(self):
        self.assertEqual(checkpoint_risk(5.0, 0.6, 0.0, 40000), "Severe")
        self.assertEqual(checkpoint_risk(5.0, 0.3, 0.0, 40000), "High")
        self.assertEqual(checkpoint_risk(5.0, 0.1, 0.0, 40000), "Moderate")
        self.assertEqual(checkpoint_risk(5.0, 0.0, 3.0, 40000), "Severe")
        self.assertEqual(checkpoint_risk(5.0, 0.0, 0.6, 40000), "Moderate")
        self.assertEqual(checkpoint_risk(5.0, 0.0, 0.2, 40000), "Low")

    def test_recommend_route_priority(self):
        r_severe = {
            "id": "r1",
            "severe_miles": 25,
            "high_miles": 0,
            "avg_risk_score": 1.5,
            "duration_seconds": 3600,
        }
        r_high = {
            "id": "r2",
            "severe_miles": 0,
            "high_miles": 50,
            "avg_risk_score": 2.0,
            "duration_seconds": 3600,
        }
        r_faster = {
            "id": "r3",
            "severe_miles": 0,
            "high_miles": 0,
            "avg_risk_score": 1.2,
            "duration_seconds": 3200,
        }
        r_slower = {
            "id": "r4",
            "severe_miles": 0,
            "high_miles": 0,
            "avg_risk_score": 1.2,
            "duration_seconds": 4000,
        }
        best = recommend_route([r_severe, r_high, r_slower, r_faster])
        self.assertEqual(best["id"], "r3")