"""
test_policy_wellbeing.py
========================
Unit tests for policy_wellbeing.py — GreenLeaf Wellbeing & Conduct Tool.

Covers:
    - Section 9 severity classification (minor vs. serious)
    - query_handbook() routing:
        - Minor conflicts → Coffee Chat response
        - Serious/ambiguous misconduct → Ombudsman routing

Note: These tests use FAISS (in-memory vector store, rebuilt on import).
      No external API calls are made.

Run:
    python -m pytest tests/test_policy_wellbeing.py -v
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.tools.policy_wellbeing import (
    classify_section_9_severity,
    query_handbook,
    SECTION_9_MINOR_QUOTE,
    SECTION_9_SERIOUS_QUOTE,
    OMBUDSMAN_EMAIL,
)


class TestPolicyWellbeingSection9(unittest.TestCase):
    """
    Tests for Section 9 conduct-related severity routing.

    Section 9 handles workplace conflicts, harassment, and misconduct.
    The bot classifies each situation as "minor" or "serious" and responds accordingly:
        - minor    → Coffee Chat suggestion (informal resolution)
        - serious  → Ombudsman contact (formal escalation)
    """

    def test_classify_section_9_severity_minor_conflict(self):
        """
        Input:    "I have a disagreement with a coworker about our shift schedule."
        Expected: severity == "minor"
        Reason:   A scheduling disagreement is a low-level workplace conflict.
                  It should be handled informally without escalation.
        """
        message = "I have a disagreement with a coworker about our shift schedule."
        severity = classify_section_9_severity(message)
        self.assertEqual(severity, "minor")

    def test_classify_section_9_severity_serious_misconduct(self):
        """
        Input:    "Someone is bullying me at work and I feel threatened."
        Expected: severity == "serious"
        Reason:   Bullying and feeling threatened are serious misconduct cases.
                  They must be escalated to the Ombudsman immediately.
        """
        message = "Someone is bullying me at work and I feel threatened."
        severity = classify_section_9_severity(message)
        self.assertEqual(severity, "serious")

    def test_query_handbook_returns_coffee_chat_for_minor_conflict(self):
        """
        Input:    "I have a conflict with a coworker over a small issue."
        Expected: answer contains "Coffee Chat"
                  source contains "Section 9" and SECTION_9_MINOR_QUOTE
        Reason:   Minor conflicts should be resolved through a Coffee Chat (informal step).
                  The source must cite the exact handbook section for transparency.
        """
        result = query_handbook("I have a conflict with a coworker over a small issue.")

        self.assertIn("Coffee Chat", result["answer"])
        self.assertIn("Section 9", result["source"])
        self.assertIn(SECTION_9_MINOR_QUOTE, result["source"])

    def test_query_handbook_returns_ombudsman_for_ambiguous_or_serious(self):
        """
        Input:    "I'm not sure if this is harassment or just a difficult conflict."
        Expected: answer contains OMBUDSMAN_EMAIL
                  source contains "Section 9" and SECTION_9_SERIOUS_QUOTE
        Reason:   When the situation is ambiguous or serious, the bot must always
                  route to the Ombudsman — never guess or dismiss the concern.
                  The Ombudsman email must appear in the answer so the employee can act.
        """
        result = query_handbook("I'm not sure if this is harassment or just a difficult conflict.")

        self.assertIn(OMBUDSMAN_EMAIL, result["answer"])
        self.assertIn("Section 9", result["source"])
        self.assertIn(SECTION_9_SERIOUS_QUOTE, result["source"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
