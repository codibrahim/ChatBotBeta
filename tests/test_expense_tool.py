"""
test_expense_tool.py
====================
Unit tests for expense_tool.py — GreenLeaf Expense Validation.

Covers:
    - Amount extraction from CHF text
    - Policy question detection
    - Alcohol detection: exact keywords, fuzzy matching, non-alcoholic negation
    - Client context detection
    - Safe meal phrase detection
    - Full validate_expense() flow: approved, rejected, manual review, policy questions

Note: check_alcohol_with_ai() is NOT tested here — it requires the Gemini API.
      All tests use deterministic helper functions only.

Run:
    python -m pytest tests/test_expense_tool.py -v
"""

import sys
import os
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.tools.expense_tool import (
    extract_amount,
    looks_like_policy_question,
    answer_expense_policy,
    contains_non_alcoholic_pattern,
    contains_specific_alcohol_keywords,
    contains_generic_alcohol_word,
    contains_fuzzy_alcohol_keywords,
    has_client_context,
    is_safe_meal_phrase,
    validate_expense,
)


# =============================================================================
# AMOUNT EXTRACTION
# =============================================================================

class TestExtractAmount(unittest.TestCase):
    """
    Tests for extract_amount() — parses CHF amounts from free text.

    Supports: "CHF", "franc", "francs", "fr", "fr."
    Returns: float if found, None if no amount detected.
    """

    def test_amount_with_chf(self):
        """
        Input:    "Lunch for 30 CHF"
        Expected: 30.0
        Reason:   Standard CHF format must be parsed correctly.
        """
        self.assertEqual(extract_amount("Lunch for 30 CHF"), 30.0)

    def test_amount_with_franc(self):
        """
        Input:    "Client dinner 25 franc"
        Expected: 25.0
        Reason:   "franc" is a valid alternative to "CHF".
        """
        self.assertEqual(extract_amount("Client dinner 25 franc"), 25.0)

    def test_amount_with_fr(self):
        """
        Input:    "Receipt: 28.50 fr"
        Expected: 28.5
        Reason:   Short form "fr" must be recognized.
        """
        self.assertEqual(extract_amount("Receipt: 28.50 fr"), 28.5)

    def test_amount_decimal(self):
        """
        Input:    "Meal was 34.99 CHF"
        Expected: 34.99
        Reason:   Decimal amounts must be parsed with full precision.
        """
        self.assertEqual(extract_amount("Meal was 34.99 CHF"), 34.99)

    def test_no_amount_returns_none(self):
        """
        Input:    "Had lunch with a client"
        Expected: None
        Reason:   No CHF amount in the message — must return None, not crash.
        """
        self.assertIsNone(extract_amount("Had lunch with a client"))

    def test_amount_case_insensitive(self):
        """
        Input:    "Total: 20 chf"
        Expected: 20.0
        Reason:   Lowercase "chf" must be parsed the same as uppercase "CHF".
        """
        self.assertEqual(extract_amount("Total: 20 chf"), 20.0)


# =============================================================================
# POLICY QUESTION DETECTION
# =============================================================================

class TestPolicyQuestionDetection(unittest.TestCase):
    """
    Tests for looks_like_policy_question() — detects general policy questions
    as opposed to specific expense validation requests.

    Policy questions are answered with static handbook text.
    Expense requests go through the full validation flow.
    """

    def test_detects_receipt_question(self):
        """
        Input:    "How do I submit my receipt?"
        Expected: True
        Reason:   Receipt submission is a policy question — answer with ScanPro info.
        """
        self.assertTrue(looks_like_policy_question("How do I submit my receipt?"))

    def test_detects_scanpro_question(self):
        """
        Input:    "What is the ScanPro app?"
        Expected: True
        Reason:   ScanPro is the required receipt submission app — policy topic.
        """
        self.assertTrue(looks_like_policy_question("What is the ScanPro app?"))

    def test_detects_limit_question(self):
        """
        Input:    "What is the maximum expense limit?"
        Expected: True
        Reason:   Asking about limits is a policy question (35 CHF per person rule).
        """
        self.assertTrue(looks_like_policy_question("What is the maximum expense limit?"))

    def test_detects_alcohol_policy_question(self):
        """
        Input:    "Can I expense alcohol?"
        Expected: True
        Reason:   Asking whether alcohol is allowed is a policy question.
        """
        self.assertTrue(looks_like_policy_question("Can I expense alcohol?"))

    def test_does_not_flag_regular_expense(self):
        """
        Input:    "Lunch with a client for 20 CHF"
        Expected: False
        Reason:   This is a specific expense claim — must go through validation, not policy.
        """
        self.assertFalse(looks_like_policy_question("Lunch with a client for 20 CHF"))

    def test_does_not_flag_holiday_question(self):
        """
        Input:    "Is May 1st a holiday in Basel?"
        Expected: False
        Reason:   Holiday questions are not expense policy — must not be intercepted here.
        """
        self.assertFalse(looks_like_policy_question("Is May 1st a holiday in Basel?"))


# =============================================================================
# POLICY ANSWER CONTENT
# =============================================================================

class TestAnswerExpensePolicy(unittest.TestCase):
    """
    Tests for answer_expense_policy() — returns static handbook answers
    for general expense policy questions.
    """

    def test_receipt_submission_answer_contains_scanpro(self):
        """
        Input:    "How do I submit my receipt?"
        Expected: answer contains "ScanPro", source contains "GreenLeaf Handbook"
        Reason:   ScanPro is the mandatory receipt submission method per the handbook.
        """
        result = answer_expense_policy("How do I submit my receipt?")
        self.assertIn("ScanPro", result["answer"])
        self.assertIn("GreenLeaf Handbook", result["source"])

    def test_limit_answer_contains_35(self):
        """
        Input:    "What is the maximum limit?"
        Expected: answer contains "35 CHF"
        Reason:   The handbook states a maximum of 35 CHF per person for client meals.
        """
        result = answer_expense_policy("What is the maximum limit?")
        self.assertIn("35 CHF", result["answer"])

    def test_alcohol_policy_answer(self):
        """
        Input:    "Can I expense alcohol?"
        Expected: answer contains "non-reimbursable"
        Reason:   Alcohol is strictly non-reimbursable under GreenLeaf expense policy.
        """
        result = answer_expense_policy("Can I expense alcohol?")
        self.assertIn("non-reimbursable", result["answer"])


# =============================================================================
# NON-ALCOHOLIC PATTERN DETECTION
# =============================================================================

class TestNonAlcoholicPattern(unittest.TestCase):
    """
    Tests for contains_non_alcoholic_pattern() — detects explicit negation phrases
    like "no alcohol", "non-alcoholic", "we did not drink alcohol".

    These phrases override generic alcohol detection — if the user explicitly
    states there was no alcohol, the expense should not be flagged.
    """

    def test_no_alcohol_phrase(self):
        """
        Input:    "We had no alcohol at the dinner"
        Expected: True
        Reason:   "no alcohol" is an explicit negation — must be detected.
        """
        self.assertTrue(contains_non_alcoholic_pattern("We had no alcohol at the dinner"))

    def test_did_not_drink_alcohol(self):
        """
        Input:    "We did not drink alcohol"
        Expected: True
        Reason:   Explicit negation phrase — overrides any generic alcohol word detection.
        """
        self.assertTrue(contains_non_alcoholic_pattern("We did not drink alcohol"))

    def test_non_alcoholic(self):
        """
        Input:    "I ordered a non-alcoholic drink"
        Expected: True
        Reason:   "non-alcoholic" clearly indicates no alcohol was consumed.
        """
        self.assertTrue(contains_non_alcoholic_pattern("I ordered a non-alcoholic drink"))

    def test_alcohol_free(self):
        """
        Input:    "It was an alcohol-free event"
        Expected: True
        Reason:   "alcohol-free" is an explicit non-alcoholic statement.
        """
        self.assertTrue(contains_non_alcoholic_pattern("It was an alcohol-free event"))

    def test_regular_expense_not_flagged(self):
        """
        Input:    "Lunch with a client for 30 CHF"
        Expected: False
        Reason:   No negation phrase — this should not trigger the non-alcoholic pattern.
        """
        self.assertFalse(contains_non_alcoholic_pattern("Lunch with a client for 30 CHF"))


# =============================================================================
# SPECIFIC ALCOHOL KEYWORD DETECTION
# =============================================================================

class TestSpecificAlcoholKeywords(unittest.TestCase):
    """
    Tests for contains_specific_alcohol_keywords() — exact matching against
    the ALCOHOL_KEYWORDS list (brands, drink types, cocktails).

    Note: the generic word "alcohol" is handled separately by
    contains_generic_alcohol_word() — not by this function.
    """

    def test_detects_wine(self):
        """
        Input:    "I had wine with the client"
        Expected: True
        Reason:   "wine" is in ALCOHOL_KEYWORDS — must be detected as alcohol.
        """
        self.assertTrue(contains_specific_alcohol_keywords("I had wine with the client"))

    def test_detects_beer(self):
        """
        Input:    "We ordered beer"
        Expected: True
        Reason:   "beer" is in ALCOHOL_KEYWORDS — must be detected.
        """
        self.assertTrue(contains_specific_alcohol_keywords("We ordered beer"))

    def test_detects_whisky(self):
        """
        Input:    "Had a whisky after dinner"
        Expected: True
        Reason:   "whisky" is in ALCOHOL_KEYWORDS — must be detected.
        """
        self.assertTrue(contains_specific_alcohol_keywords("Had a whisky after dinner"))

    def test_detects_jack_daniels(self):
        """
        Input:    "I had jack daniels with a client"
        Expected: True
        Reason:   "jack daniels" is a known alcohol brand in ALCOHOL_KEYWORDS.
        """
        self.assertTrue(contains_specific_alcohol_keywords("I had jack daniels with a client"))

    def test_detects_guinness(self):
        """
        Input:    "Two Guinness at the pub"
        Expected: True
        Reason:   "guinness" is a known beer brand in ALCOHOL_KEYWORDS.
        """
        self.assertTrue(contains_specific_alcohol_keywords("Two Guinness at the pub"))

    def test_detects_prosecco(self):
        """
        Input:    "We opened a prosecco"
        Expected: True
        Reason:   "prosecco" is a sparkling wine in ALCOHOL_KEYWORDS.
        """
        self.assertTrue(contains_specific_alcohol_keywords("We opened a prosecco"))

    def test_generic_alcohol_word_not_flagged_here(self):
        """
        Input:    "We had no alcohol"
        Expected: False
        Reason:   The word "alcohol" alone is excluded from this function.
                  It is handled by contains_generic_alcohol_word() to allow
                  negation phrases like "no alcohol" to work correctly.
        """
        self.assertFalse(contains_specific_alcohol_keywords("We had no alcohol"))

    def test_safe_meal_not_flagged(self):
        """
        Input:    "Lunch with a client for 30 CHF"
        Expected: False
        Reason:   No alcohol keywords present — must not be flagged.
        """
        self.assertFalse(contains_specific_alcohol_keywords("Lunch with a client for 30 CHF"))


# =============================================================================
# GENERIC ALCOHOL WORD DETECTION
# =============================================================================

class TestGenericAlcoholWord(unittest.TestCase):
    """
    Tests for contains_generic_alcohol_word() — detects the standalone word "alcohol"
    using word boundaries (\b), to avoid false positives inside compound words.
    """

    def test_detects_standalone_alcohol(self):
        """
        Input:    "There was alcohol at the dinner"
        Expected: True
        Reason:   Standalone "alcohol" must be detected when not negated.
        """
        self.assertTrue(contains_generic_alcohol_word("There was alcohol at the dinner"))

    def test_does_not_match_inside_word(self):
        """
        Input:    "It was a nonalcoholic beverage"
        Expected: False
        Reason:   "alcohol" inside "nonalcoholic" must NOT match due to word boundary check.
        """
        self.assertFalse(contains_generic_alcohol_word("It was a nonalcoholic beverage"))

    def test_clean_meal_not_flagged(self):
        """
        Input:    "Lunch for 25 CHF with a client"
        Expected: False
        Reason:   No alcohol word present — must return False.
        """
        self.assertFalse(contains_generic_alcohol_word("Lunch for 25 CHF with a client"))


# =============================================================================
# FUZZY ALCOHOL DETECTION
# =============================================================================

class TestFuzzyAlcoholKeywords(unittest.TestCase):
    """
    Tests for contains_fuzzy_alcohol_keywords() — catches typos and misspellings
    of known alcohol words using difflib.get_close_matches (cutoff: 0.88).

    Example: "guiness" → matches "guinness"
    """

    def test_detects_guiness_misspelling(self):
        """
        Input:    "Two guiness at the bar"
        Expected: True
        Reason:   "guiness" is close enough to "guinness" (cutoff 0.88) to be caught.
        """
        self.assertTrue(contains_fuzzy_alcohol_keywords("Two guiness at the bar"))

    def test_detects_wiskey_misspelling(self):
        """
        Input:    "I had a wiskey"
        Expected: True
        Reason:   "wiskey" is in ALCOHOL_KEYWORDS directly (common misspelling of whiskey).
        """
        self.assertTrue(contains_fuzzy_alcohol_keywords("I had a wiskey"))

    def test_clean_word_not_flagged(self):
        """
        Input:    "Chicken sandwich for 15 CHF"
        Expected: False
        Reason:   No words are close to any alcohol keyword — must not be flagged.
        """
        self.assertFalse(contains_fuzzy_alcohol_keywords("Chicken sandwich for 15 CHF"))


# =============================================================================
# CLIENT CONTEXT DETECTION
# =============================================================================

class TestClientContext(unittest.TestCase):
    """
    Tests for has_client_context() — checks whether an external business contact
    is mentioned in the expense claim.

    GreenLeaf policy: client meals are only reimbursable if at least one
    external client, customer, guest, prospect, or business partner is present.
    """

    def test_detects_client(self):
        """
        Input:    "Lunch with a client"
        Expected: True
        Reason:   "client" is a valid external contact keyword.
        """
        self.assertTrue(has_client_context("Lunch with a client"))

    def test_detects_customer(self):
        """
        Input:    "Dinner with a customer"
        Expected: True
        Reason:   "customer" is a valid external contact keyword.
        """
        self.assertTrue(has_client_context("Dinner with a customer"))

    def test_detects_guest(self):
        """
        Input:    "Meeting with an external guest"
        Expected: True
        Reason:   "guest" is a valid external contact keyword.
        """
        self.assertTrue(has_client_context("Meeting with an external guest"))

    def test_detects_business_partner(self):
        """
        Input:    "Meal with a business partner"
        Expected: True
        Reason:   "business partner" is a valid external contact keyword.
        """
        self.assertTrue(has_client_context("Meal with a business partner"))

    def test_internal_lunch_not_flagged(self):
        """
        Input:    "Team lunch for 20 CHF"
        Expected: False
        Reason:   Internal team lunches do not qualify — no external contact mentioned.
        """
        self.assertFalse(has_client_context("Team lunch for 20 CHF"))


# =============================================================================
# SAFE MEAL PHRASE CHECK
# =============================================================================

class TestSafeMealPhrase(unittest.TestCase):
    """
    Tests for is_safe_meal_phrase() — determines whether an extracted item phrase
    is clearly a food item (not an ambiguous drink).

    Used to avoid sending obvious meal items (pizza, lunch) to AI for alcohol audit.
    """

    def test_lunch_is_safe(self):
        """
        Input:    "lunch"
        Expected: True
        Reason:   "lunch" is in SAFE_MEAL_WORDS — no need for alcohol audit.
        """
        self.assertTrue(is_safe_meal_phrase("lunch"))

    def test_pizza_is_safe(self):
        """
        Input:    "pizza"
        Expected: True
        Reason:   "pizza" is in SAFE_MEAL_WORDS — clearly not alcohol.
        """
        self.assertTrue(is_safe_meal_phrase("pizza"))

    def test_cocktail_is_not_safe(self):
        """
        Input:    "cocktail"
        Expected: False
        Reason:   "cocktail" is not in SAFE_MEAL_WORDS — ambiguous, may contain alcohol.
        """
        self.assertFalse(is_safe_meal_phrase("cocktail"))

    def test_empty_string_is_not_safe(self):
        """
        Input:    ""
        Expected: False
        Reason:   Empty phrase has no meal words — must return False safely.
        """
        self.assertFalse(is_safe_meal_phrase(""))

    def test_none_is_not_safe(self):
        """
        Input:    None
        Expected: False
        Reason:   None input must not crash — must return False gracefully.
        """
        self.assertFalse(is_safe_meal_phrase(None))


# =============================================================================
# FULL validate_expense() FLOW
# =============================================================================

class TestValidateExpenseApproved(unittest.TestCase):
    """
    Happy path — expense claims that should be approved.

    Conditions for approval:
        - Amount ≤ 35 CHF
        - No alcohol detected
        - External client present
    """

    def test_approved_simple_lunch(self):
        """
        Input:    "Lunch with a client for 30 CHF"
        Expected: answer contains "Approved" and "ScanPro"
        Reason:   30 CHF ≤ 35 limit, no alcohol, client present — all conditions met.
        """
        result = validate_expense("Lunch with a client for 30 CHF")
        self.assertIn("Approved", result["answer"])
        self.assertIn("ScanPro", result["answer"])

    def test_approved_under_limit(self):
        """
        Input:    "Client dinner for 20 CHF, no alcohol"
        Expected: answer contains "Approved"
        Reason:   20 CHF is well under limit, explicit no alcohol, client present.
        """
        result = validate_expense("Client dinner for 20 CHF, no alcohol")
        self.assertIn("Approved", result["answer"])

    def test_approved_explicitly_non_alcoholic(self):
        """
        Input:    "Client dinner for 25 CHF, we did not drink alcohol"
        Expected: answer contains "Approved"
        Reason:   Explicit negation "did not drink alcohol" overrides generic detection.
        """
        result = validate_expense("Client dinner for 25 CHF, we did not drink alcohol")
        self.assertIn("Approved", result["answer"])


class TestValidateExpenseRejected(unittest.TestCase):
    """
    Error path — expense claims that should be rejected.

    Rejection reasons: over 35 CHF limit, alcohol detected, no external client.
    """

    def test_rejected_over_limit(self):
        """
        Input:    "Lunch with a client for 50 CHF"
        Expected: answer contains "Rejected" and "35 CHF"
        Reason:   50 CHF exceeds the 35 CHF per person limit.
        """
        result = validate_expense("Lunch with a client for 50 CHF")
        self.assertIn("Rejected", result["answer"])
        self.assertIn("35 CHF", result["answer"])

    def test_rejected_alcohol_detected(self):
        """
        Input:    "Wine for 20 CHF with a client"
        Expected: answer contains "Rejected"
        Reason:   "wine" is a known alcohol keyword — expense must be rejected.
        """
        result = validate_expense("Wine for 20 CHF with a client")
        self.assertIn("Rejected", result["answer"])

    def test_rejected_no_client(self):
        """
        Input:    "Team lunch for 25 CHF"
        Expected: answer contains "Rejected" and "external client"
        Reason:   No external contact mentioned — internal meals are not reimbursable.
        """
        result = validate_expense("Team lunch for 25 CHF")
        self.assertIn("Rejected", result["answer"])
        self.assertIn("external client", result["answer"])

    def test_rejected_alcohol_and_over_limit(self):
        """
        Input:    "Beer and dinner with a client for 60 CHF"
        Expected: answer contains "Rejected"
        Reason:   Both alcohol ("beer") and over-limit (60 CHF) violations present.
        """
        result = validate_expense("Beer and dinner with a client for 60 CHF")
        self.assertIn("Rejected", result["answer"])

    def test_rejected_known_brand(self):
        """
        Input:    "Jack Daniels with a client for 25 CHF"
        Expected: answer contains "Rejected"
        Reason:   "Jack Daniels" is a known alcohol brand in ALCOHOL_KEYWORDS.
        """
        result = validate_expense("Jack Daniels with a client for 25 CHF")
        self.assertIn("Rejected", result["answer"])


class TestValidateExpenseManualReview(unittest.TestCase):
    """
    Edge cases — ambiguous claims that cannot be safely auto-approved or rejected.
    These are sent to manual review instead of being auto-decided.
    """

    def test_manual_review_no_amount(self):
        """
        Input:    "Had lunch with a client"
        Expected: answer contains "could not safely validate"
        Reason:   No CHF amount detected — cannot validate without the amount.
        """
        result = validate_expense("Had lunch with a client")
        self.assertIn("could not safely validate", result["answer"])

    def test_source_always_present(self):
        """
        Input:    "Lunch with a client for 30 CHF"
        Expected: source contains "GreenLeaf Handbook"
        Reason:   Every response must include a source citation from the handbook.
        """
        result = validate_expense("Lunch with a client for 30 CHF")
        self.assertIn("GreenLeaf Handbook", result["source"])


class TestValidateExpensePolicyQuestions(unittest.TestCase):
    """
    Policy questions passed to validate_expense() must be routed to
    answer_expense_policy() and return handbook text, not validation results.
    """

    def test_receipt_question(self):
        """
        Input:    "How do I submit my receipt?"
        Expected: answer contains "ScanPro"
        Reason:   Receipt submission is a policy question — answer with ScanPro info.
        """
        result = validate_expense("How do I submit my receipt?")
        self.assertIn("ScanPro", result["answer"])

    def test_limit_question(self):
        """
        Input:    "What is the maximum limit per person?"
        Expected: answer contains "35 CHF"
        Reason:   Asking about the limit is a policy question — answer with 35 CHF rule.
        """
        result = validate_expense("What is the maximum limit per person?")
        self.assertIn("35 CHF", result["answer"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
