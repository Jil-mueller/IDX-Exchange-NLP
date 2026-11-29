import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from compliance_checker import ComplianceChecker


checker = ComplianceChecker()

# Known violations and their expected categories
test_cases = [
    ("No children allowed", "familial_status"),
    ("Adults only community", "familial_status"),
    ("Perfect for singles", "familial_status"),
    ("No wheelchairs permitted", "disability"),
    ("Must be able-bodied", "disability"),
    ("White neighborhood", "race"),
    ("No black tenants", "race"),
    ("Christian community", "religion"),
    ("Jewish neighborhood", "religion"),
    ("No immigrants", "national_origin"),
    ("American tenants only", "national_origin"),
    ("Men only", "sex"),
    ("Women only", "sex"),
    ("No colored tenants", "color"),
]

# Neutral descriptions that should not produce errors
neutral_cases = [
    "Beautiful home with a large kitchen.",
    "Wheelchair accessible entrance.",
    "Recently renovated three-bedroom home.",
    "Located near parks and shopping.",
    "Spacious home with a fenced backyard.",
    "Features include a swimming pool and garage.",
]

true_positives = 0
false_negatives = 0
false_positives = 0
true_negatives = 0

print("\nFAIR HOUSING EVALUATION")
print("=" * 50)

# Test known violations
for text, expected_category in test_cases:

    result = checker.check_listing(text)

    detected = any(
        v["category"] == expected_category
        and v["severity"] in ["error", "warning"]
        for v in result["violations"]
    )

    if detected:
        true_positives += 1
    else:
        false_negatives += 1
        print("MISSED:", text)

# Test neutral descriptions
for text in neutral_cases:

    result = checker.check_listing(text)

    detected = any(
        v["severity"] in ["error", "warning"]
        for v in result["violations"]
    )

    if detected:
        false_positives += 1
        print("FALSE POSITIVE:", text)
    else:
        true_negatives += 1

# Calculate metrics
recall = true_positives / (true_positives + false_negatives)

precision = (
    true_positives / (true_positives + false_positives)
    if true_positives + false_positives > 0
    else 0
)

print("\nEVALUATION RESULTS")
print("-" * 50)
print("True positives:", true_positives)
print("False negatives:", false_negatives)
print("False positives:", false_positives)
print("True negatives:", true_negatives)

print(f"\nRecall: {recall * 100:.2f}%")
print(f"Precision: {precision * 100:.2f}%")

print("\nTARGET CHECK")
print("100% Recall:", recall == 1.0)
print("Precision > 80%:", precision > 0.80)
