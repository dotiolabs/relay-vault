"""Unit tests for geospatial calculations and smart rental pricing."""

import unittest

from backend.geo import calculate_porter_dispatch, haversine_km, relative_km_offset
from backend.pricing import calculate_rental_quote, recommended_damage_award


class PricingAndGeoTests(unittest.TestCase):
    def test_haversine_zero_and_positive(self) -> None:
        self.assertEqual(haversine_km(12.9716, 77.6412, 12.9716, 77.6412), 0.0)
        dist = haversine_km(12.9716, 77.6412, 12.9352, 77.6245)
        self.assertGreater(dist, 3.0)
        self.assertLess(dist, 6.0)

    def test_relative_offset_signs(self) -> None:
        dx, dy = relative_km_offset(12.9716, 77.6412, 12.9816, 77.6512)
        self.assertGreater(dx, 0)
        self.assertGreater(dy, 0)

    def test_porter_dispatch_scales(self) -> None:
        near = calculate_porter_dispatch(0.5)
        far = calculate_porter_dispatch(12.0)
        self.assertGreater(far["porter_fee_vt"], near["porter_fee_vt"])
        self.assertGreater(far["eta_minutes"], near["eta_minutes"])

    def test_smart_day_cap_and_trust_discount(self) -> None:
        quote = calculate_rental_quote(
            hourly_rate=10,
            daily_rate=50,
            base_deposit_vt=200,
            duration_unit="hours",
            duration_value=8,
            porter_fee_vt=12,
            borrower_trust_score=97,
        )
        # 8 * 10 = 80 VT exceeds 1-day rate of 50 VT -> capped at 50 VT
        self.assertTrue(quote["smart_cap_applied"])
        self.assertEqual(quote["rental_fee_vt"], 50)
        self.assertEqual(quote["smart_savings_vt"], 30)
        # Trust >= 95 gets 15% lower token lock: 200 * 0.85 = 170 VT
        self.assertTrue(quote["trust_discount_applied"])
        self.assertEqual(quote["escrow_token_vt"], 170)
        self.assertEqual(quote["total_upfront_vt"], 50 + 12 + 170)

    def test_damage_tier_awards(self) -> None:
        self.assertEqual(recommended_damage_award(200, "NONE"), 0)
        self.assertEqual(recommended_damage_award(200, "MINOR_COSMETIC"), 30)
        self.assertEqual(recommended_damage_award(200, "TOTAL_LOSS"), 200)


if __name__ == "__main__":
    unittest.main()
