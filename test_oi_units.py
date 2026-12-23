import unittest
from decimal import Decimal
from datetime import date
from types import SimpleNamespace

from services.oi_units import to_lots, valid_lot_size, with_oi_lots
from sync_lot_sizes import expired_option_metadata


class LotConversionTest(unittest.TestCase):
    def test_exact_signed_lots(self):
        self.assertEqual(to_lots(22_816_000, 1150), 19840)
        self.assertEqual(to_lots(-4600, 1150), -4)
        self.assertEqual(to_lots(0, 1150), 0)
        self.assertEqual(to_lots(Decimal("18400"), 1150), 16)

    def test_missing_invalid_and_fractional_values(self):
        for size in (None, 0, -1, "nan", "Infinity", "1.5"):
            self.assertIsNone(valid_lot_size(size))
            self.assertIsNone(to_lots(100, size))
        self.assertIsNone(to_lots(1001, 50))
        self.assertIsNone(to_lots(None, 50))
        point = with_oi_lots({"oi": 1001, "daily_change_oi": -100, "lot_size": 50})
        self.assertEqual(point["oi"], 1001)
        self.assertIsNone(point["oi_lots"])
        self.assertEqual(point["daily_change_oi_lots"], -2)
        self.assertEqual(point["oi_lot_issues"], ["oi"])

    def test_expired_contract_identity_is_verified(self):
        record = {"instrument_key": "BSE_FO|123|22-10-2026", "expiry": "2026-10-22", "underlying_key": "BSE_INDEX|SENSEX", "lot_size": 20}
        client = SimpleNamespace(_get=lambda *args: [record, {**record, "expiry": "2026-10-29"}, {**record, "underlying_key": "OTHER"}])
        records = expired_option_metadata(client, [("SENSEX", "BSE_INDEX|SENSEX", date(2026, 10, 22))])
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["instrument_key"], "BSE_FO|123")
        self.assertEqual(records[0]["lot_size"], 20)
