"""
test_holiday_tool.py
====================
Unit tests for holiday_tool.py — GreenLeaf Swiss Holiday Checker.

Covers:
    - Known nationwide holidays (Swiss National Day)
    - Canton-specific holidays (Labour Day in BS)
    - Negative cases (holiday in VD but not in BS)
    - Invalid canton handling (ValueError expected)

Note: These tests call the live OpenHolidays API.
      They require an internet connection to pass.

Run:
    python -m pytest tests/test_holiday_tool.py -v
"""

import sys
import os
import unittest
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.tools.holiday_tool import SwissHolidayChecker


class TestSwissHolidayChecker(unittest.TestCase):
    """
    Tests for SwissHolidayChecker — Swiss public holiday lookup via OpenHolidays API.

    setUp() runs before every test — initializes the checker once and reuses it.
    """

    def setUp(self):
        """Initialize SwissHolidayChecker in English before each test."""
        self.checker = SwissHolidayChecker(language="EN")

    def test_swiss_national_day(self):
        """
        Input:    date(2026, 8, 1), canton="BS"
        Expected: holiday_info is not None AND holiday_info.nationwide == True
        Reason:   August 1st is Swiss National Day — a nationwide holiday in all cantons.
        """
        test_date = date(2026, 8, 1)
        canton = "BS"

        holiday_info = self.checker.get_holiday(test_date, canton)

        # Must find a holiday object (not None)
        self.assertIsNotNone(
            holiday_info,
            f"Expected {test_date} to be a holiday in {canton}"
        )

        # Must be flagged as nationwide (applies to all 26 cantons)
        self.assertTrue(
            holiday_info.nationwide,
            "Swiss National Day should be a nationwide holiday"
        )

    def test_negative_output_federal_fast_monday_in_BS(self):
        """
        Input:    date(2026, 9, 21), canton="BS"
        Expected: is_holiday == False
        Reason:   Federal Fast Monday (Lundi du Jeûne) is a public holiday in Vaud (VD)
                  but NOT in Basel-Stadt (BS). The checker must return False for BS.
        """
        test_date = date(2026, 9, 21)
        canton = "BS"

        is_holiday = self.checker.is_holiday(test_date, canton)

        self.assertFalse(
            is_holiday,
            f"Expected {test_date} NOT to be a holiday in {canton}"
        )

    def test_labour_day_specific_cantons(self):
        """
        Input:    date(2026, 5, 1), canton="BS"
        Expected: is_holiday == True
        Reason:   Labour Day (May 1st) is a public holiday in Basel-Stadt (BS).
                  It is NOT nationwide — only applies to certain cantons.
        """
        test_date = date(2026, 5, 1)
        canton = "BS"

        is_holiday = self.checker.is_holiday(test_date, canton)

        self.assertTrue(
            is_holiday,
            f"Expected {test_date} to be a holiday in {canton}"
        )

    def test_invalid_canton_handling(self):
        """
        Input:    date(2026, 1, 1), canton="XX"
        Expected: ValueError raised
        Reason:   "XX" is not a valid Swiss canton code.
                  The checker must raise ValueError instead of silently returning wrong data.
        """
        with self.assertRaises(ValueError):
            self.checker.is_holiday(date(2026, 1, 1), "XX")


if __name__ == "__main__":
    unittest.main(verbosity=2)
