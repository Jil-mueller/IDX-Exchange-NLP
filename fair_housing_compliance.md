
# Fair Housing Compliance Checker

## 1. Overview

The Fair Housing Compliance Checker is a Python-based screening tool that reviews real estate listing descriptions for potentially discriminatory language.

Its purpose is to identify phrases that may indicate a preference, limitation, or exclusion involving protected characteristics before a listing is published.

The checker uses regular expressions to identify predefined phrases and assigns each finding a severity level.

This tool is intended to assist human reviewers. It does not make legal determinations or guarantee that a listing complies with all applicable fair housing laws.

## 2. Fair Housing Act

The federal Fair Housing Act prohibits discrimination in housing based on seven protected characteristics:

- Race
- Color
- National origin
- Religion
- Sex
- Familial status
- Disability

The Act applies to many housing-related activities, including the sale and rental of housing.

Some statutory exemptions and additional state or local protections may apply. The checker focuses on common language risks and does not attempt to evaluate every legal circumstance.

## 3. Detected Categories

The current pattern library checks for potentially problematic language involving:

| Category | Example phrases |
|---|---|
| Familial status | "No children allowed", "Adults only", "Perfect for singles" |
| Disability | "No wheelchairs", "Must be able-bodied" |
| Race | "White neighborhood", "No black tenants" |
| Color | "No colored tenants" |
| Religion | "Christian community", "Jewish neighborhood" |
| National origin | "No immigrants", "American tenants only" |
| Sex | "Men only", "Women only" |

The checker also recognizes certain phrases that describe accessibility features, such as "wheelchair accessible entrance." These are informational findings rather than violations.

A flagged phrase does not automatically establish unlawful discrimination. Context matters.

## 4. Severity Levels

The checker uses three severity levels:

### Error
A potentially explicit discriminatory restriction or exclusion.

Examples:
- No children allowed
- No black tenants
- Must be able-bodied

An error causes the listing's `compliant` field to be False.

### Warning
Language that may suggest a preference or require additional context.

Examples:
- Perfect for singles
- Diverse area
- Female preferred

Warnings cause the listing's `requires_review` field to be True.

### Info
Neutral information that may be relevant to fair housing review but does not itself indicate a violation.

Example:
- Wheelchair accessible entrance

Informational findings do not independently cause the listing to require review.

## 5. How the Checker Works

The `ComplianceChecker` class is implemented in:

`scripts/compliance_checker.py`

The `check_listing(text)` method:

1. Accepts a listing description.
2. Searches the text against predefined regular-expression patterns.
3. Records matching phrases and their categories.
4. Assigns severity levels and explanatory messages.
5. Returns an overall compliance status and a list of findings.

Example:

```python
from compliance_checker import ComplianceChecker

checker = ComplianceChecker()

listing = "Beautiful home. No children allowed."

result = checker.check_listing(listing)

print(result)
```

The returned dictionary includes:

- `compliant`: Whether any error-level findings were detected.
- `requires_review`: Whether an error or warning was detected.
- `violations`: The list of findings, including category, matched phrase, severity, message, and position.
- `total_findings`: The number of findings.

## 6. Evaluation

The checker was evaluated using a manually prepared test dataset containing:

- 14 descriptions with known potentially discriminatory phrases.
- 6 neutral listing descriptions.

Initial evaluation results:

| Metric | Result |
|---|---:|
| True positives | 14 |
| False negatives | 0 |
| False positives | 0 |
| True negatives | 6 |
| Recall | 100% |
| Precision | 100% |

Recall measures how many known violations were detected.

Precision measures how many flagged examples were actual positive examples in the test dataset.

These results meet the initial project targets of 100% recall and greater than 80% precision on this test set. The dataset is small and manually selected, so these metrics should not be interpreted as guaranteed real-world performance.

## 7. Listing Review Workflow

The compliance checker should be used as an initial screening step before a listing is published.

Recommended workflow:

1. A listing description is submitted.
2. The compliance checker analyzes the description.
3. Error-level findings prevent automatic publication and require correction.
4. Warning-level findings are sent for human review.
5. Informational findings are displayed to the reviewer.
6. The listing proceeds through the normal publication process after the required review.

The checker should never be the sole basis for making a legal compliance decision.

## 8. Limitations and Future Improvements

Current limitations include:

- The pattern library only detects phrases explicitly included in its rules.
- Different wording or misspellings may not be detected.
- A phrase may be harmless in one context but problematic in another.
- The checker does not understand the full meaning of a listing description.
- State and local fair housing requirements may provide additional protections.

Potential future improvements:

- Expand the pattern library with additional phrase variations.
- Add larger, independently reviewed evaluation datasets.
- Improve contextual analysis to reduce false positives.
- Add a review interface for compliance findings.
- Integrate the checker into the listing submission process.

## 9. References

- U.S. Department of Housing and Urban Development (HUD), Housing Discrimination Under the Fair Housing Act:
  https://www.hud.gov/program_offices/fair_housing_equal_opp/fair_housing_act_overview

- HUD, Fair Housing Advertising Regulations:
  https://hud.gov/sites/dfiles/FHEO/documents/BBE%20Part%20109%20Fair%20Housing%20Advertising.pdf
