import copy
import json
import unittest
from datetime import datetime, timezone, timedelta

from app.seed import validate_seed_data, are_datetimes_equal, resolve_seed_path

# Load the actual seed_data.json as a base fixture
with open(resolve_seed_path(), "r", encoding="utf-8") as f:
    VALID_FIXTURE = json.load(f)


class TestSeedValidation(unittest.TestCase):
    def test_valid_existing_seed_data(self):
        """Verify that the official seed_data.json passes validation cleanly."""
        validated = validate_seed_data(VALID_FIXTURE)
        self.assertEqual(len(validated), 49)
        total_tiers = sum(len(e["ticket_types"]) for e in validated)
        self.assertEqual(total_tiers, 98)

    def test_preserve_event_categories(self):
        """Verify that all seven event categories survive seed validation."""
        validated = validate_seed_data(VALID_FIXTURE)
        categories = {event["category"] for event in validated}
        self.assertEqual(len(categories), 7)
        self.assertEqual(
            {event["category"] for event in validated},
            {
                "Music & Concerts",
                "Technology & Conferences",
                "Comedy & Entertainment",
                "Arts & Creativity",
                "Food & Drink",
                "Sports & Fitness",
                "Lifestyle & Culture",
            },
        )

    def test_reject_unsupported_event_category(self):
        """Verify that unsupported event categories are rejected."""
        data = copy.deepcopy(VALID_FIXTURE)
        data[0]["category"] = "Unknown Category"
        with self.assertRaises(ValueError) as ctx:
            validate_seed_data(data)
        self.assertIn("Invalid category", str(ctx.exception))

    def test_default_missing_event_category(self):
        """Verify that events without a category use the legacy default."""
        data = copy.deepcopy(VALID_FIXTURE)
        data[0].pop("category")
        validated = validate_seed_data(data)
        self.assertEqual(validated[0]["category"], "Music & Concerts")
    def test_reject_naive_timestamp(self):
        """Verify that starts_at without timezone offset is rejected."""
        data = copy.deepcopy(VALID_FIXTURE)
        data[0]["starts_at"] = "2026-12-15T18:30:00"  # Missing timezone offset
        with self.assertRaises(ValueError) as ctx:
            validate_seed_data(data)
        self.assertIn("must include explicit timezone offset", str(ctx.exception))

    def test_reject_float_price(self):
        """Verify that a float price_paise is rejected."""
        data = copy.deepcopy(VALID_FIXTURE)
        data[0]["ticket_types"][0]["price_paise"] = 499.50
        with self.assertRaises(ValueError) as ctx:
            validate_seed_data(data)
        self.assertIn("must be a strict JSON integer", str(ctx.exception))

    def test_reject_numeric_string_capacity(self):
        """Verify that a numeric string capacity is rejected."""
        data = copy.deepcopy(VALID_FIXTURE)
        data[0]["ticket_types"][0]["capacity"] = "300"
        with self.assertRaises(ValueError) as ctx:
            validate_seed_data(data)
        self.assertIn("must be a strict JSON integer", str(ctx.exception))

    def test_reject_boolean_inventory_counter(self):
        """Verify that boolean true/false is rejected for held/sold counters."""
        data = copy.deepcopy(VALID_FIXTURE)
        data[0]["ticket_types"][0]["held"] = False  # in Python bool is subclass of int; strict int rejects it
        with self.assertRaises(ValueError) as ctx:
            validate_seed_data(data)
        self.assertIn("must be a strict JSON integer", str(ctx.exception))

    def test_reject_duplicate_event_uuid(self):
        """Verify that duplicate event UUIDs are rejected."""
        data = copy.deepcopy(VALID_FIXTURE)
        data[1]["id"] = data[0]["id"]
        with self.assertRaises(ValueError) as ctx:
            validate_seed_data(data)
        self.assertIn("Duplicate event UUID detected", str(ctx.exception))

    def test_reject_duplicate_tier_uuid(self):
        """Verify that duplicate tier UUIDs across events are rejected."""
        data = copy.deepcopy(VALID_FIXTURE)
        data[1]["ticket_types"][0]["id"] = data[0]["ticket_types"][0]["id"]
        with self.assertRaises(ValueError) as ctx:
            validate_seed_data(data)
        self.assertIn("Duplicate ticket tier UUID detected", str(ctx.exception))

    def test_reject_duplicate_tier_name_within_event(self):
        """Verify that duplicate tier names within the same event are rejected."""
        data = copy.deepcopy(VALID_FIXTURE)
        data[0]["ticket_types"][1]["name"] = data[0]["ticket_types"][0]["name"]
        with self.assertRaises(ValueError) as ctx:
            validate_seed_data(data)
        self.assertIn("Duplicate tier name", str(ctx.exception))

    def test_are_datetimes_equal_equivalent_aware(self):
        """Verify that equivalent timezone-aware timestamps compare as equal."""
        kolkata_tz = timezone(timedelta(hours=5, minutes=30))
        dt_kolkata = datetime(2026, 12, 15, 18, 30, 0, tzinfo=kolkata_tz)
        dt_utc = datetime(2026, 12, 15, 13, 0, 0, tzinfo=timezone.utc)
        self.assertTrue(are_datetimes_equal(dt_kolkata, dt_utc))

    def test_are_datetimes_equal_different_aware(self):
        """Verify that different timezone-aware timestamps compare as unequal."""
        kolkata_tz = timezone(timedelta(hours=5, minutes=30))
        dt_kolkata = datetime(2026, 12, 15, 18, 30, 0, tzinfo=kolkata_tz)
        dt_different = datetime(2026, 12, 15, 13, 1, 0, tzinfo=timezone.utc)
        self.assertFalse(are_datetimes_equal(dt_kolkata, dt_different))

    def test_are_datetimes_equal_naive_first(self):
        """Verify that a naive first datetime raises ValueError."""
        dt_naive = datetime(2026, 12, 15, 18, 30, 0)
        dt_aware = datetime(2026, 12, 15, 18, 30, 0, tzinfo=timezone.utc)
        with self.assertRaises(ValueError) as ctx:
            are_datetimes_equal(dt_naive, dt_aware)
        self.assertIn("First datetime argument must be timezone-aware", str(ctx.exception))

    def test_are_datetimes_equal_naive_second(self):
        """Verify that a naive second datetime raises ValueError."""
        dt_aware = datetime(2026, 12, 15, 18, 30, 0, tzinfo=timezone.utc)
        dt_naive = datetime(2026, 12, 15, 18, 30, 0)
        with self.assertRaises(ValueError) as ctx:
            are_datetimes_equal(dt_aware, dt_naive)
        self.assertIn("Second datetime argument must be timezone-aware", str(ctx.exception))

    def test_are_datetimes_equal_both_naive(self):
        """Verify that both naive datetimes raise ValueError."""
        dt_naive1 = datetime(2026, 12, 15, 18, 30, 0)
        dt_naive2 = datetime(2026, 12, 15, 18, 30, 0)
        with self.assertRaises(ValueError) as ctx:
            are_datetimes_equal(dt_naive1, dt_naive2)
        self.assertIn("First datetime argument must be timezone-aware", str(ctx.exception))

    def test_reject_empty_string_fields(self):
        """Verify that empty or whitespace strings for event fields are rejected."""
        data = copy.deepcopy(VALID_FIXTURE)
        data[0]["venue"] = "   "
        with self.assertRaises(ValueError) as ctx:
            validate_seed_data(data)
        self.assertIn("must be a non-empty string", str(ctx.exception))

    def test_reject_non_dict_event_or_tier(self):
        """Verify that non-object event or tier entries are rejected."""
        data = copy.deepcopy(VALID_FIXTURE)
        data[0]["ticket_types"][0] = "General Ticket"
        with self.assertRaises(ValueError) as ctx:
            validate_seed_data(data)
        self.assertIn("must be a JSON object", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
