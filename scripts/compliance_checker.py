import re


class ComplianceChecker:

    def __init__(self):

        # Each pattern has a category, severity, and explanation.
        self.prohibited_patterns = {

            "familial_status": [
                {
                    "pattern": r"\bno children allowed\b|\bno children\b",
                    "severity": "error",
                    "message": "Explicit exclusion of families with children."
                },
                {
                    "pattern": r"\badults only\b|\bchildren not allowed\b",
                    "severity": "error",
                    "message": "Language restricting occupancy based on familial status."
                },
                {
                    "pattern": r"\bperfect for singles\b|\bideal for singles\b",
                    "severity": "warning",
                    "message": "Suggests a preference based on familial status."
                },
                {
                    "pattern": r"\badult community\b|\bmature adults\b",
                    "severity": "warning",
                    "message": "Review for possible familial-status or age-related restrictions and applicable housing exemptions."
                }
            ],

            "disability": [
                {
                    "pattern": r"\bno wheelchairs\b|\bmust be able-bodied\b",
                    "severity": "error",
                    "message": "Potential exclusion based on disability."
                },
                {
                    "pattern": r"\bable-bodied tenants only\b",
                    "severity": "error",
                    "message": "Explicit preference based on physical ability."
                },
                {
                    "pattern": r"\bwheelchair accessible\b|\baccessible entrance\b",
                    "severity": "info",
                    "message": "Describes an accessibility feature, not a violation."
                }
            ],

            "race": [
                {
                    "pattern": r"\bwhite neighborhood\b|\bwhite community\b",
                    "severity": "error",
                    "message": "Describes a neighborhood using racial characteristics."
                },
                {
                    "pattern": r"\bno black tenants\b|\bno white tenants\b",
                    "severity": "error",
                    "message": "Explicit racial exclusion."
                },
                {
                    "pattern": r"\bethnic neighborhood\b|\bdiverse area\b",
                    "severity": "warning",
                    "message": "References neighborhood demographics; review context."
                }
            ],

            "color": [
                {
                    "pattern": r"\bcolored tenants only\b|\bno colored tenants\b",
                    "severity": "error",
                    "message": "Potential discrimination based on color."
                }
            ],

            "religion": [
                {
                    "pattern": r"\bchristian community\b|\bjewish neighborhood\b",
                    "severity": "error",
                    "message": "Describes housing or neighborhood using religious characteristics."
                },
                {
                    "pattern": r"\bmuslims only\b|\bchristians only\b|\bno muslims\b",
                    "severity": "error",
                    "message": "Potential religious preference or exclusion."
                }
            ],

            "national_origin": [
                {
                    "pattern": r"\bno immigrants\b|\bamerican tenants only\b",
                    "severity": "error",
                    "message": "Potential discrimination based on national origin."
                },
                {
                    "pattern": r"\benglish speakers only\b",
                    "severity": "warning",
                    "message": "Language restriction may act as a proxy for national origin discrimination."
                }
            ],

            "sex": [
                {
                    "pattern": r"\bmen only\b|\bwomen only\b",
                    "severity": "error",
                    "message": "Potential preference or exclusion based on sex."
                },
                {
                    "pattern": r"\bmales only\b|\bfemales only\b",
                    "severity": "error",
                    "message": "Potential sex-based restriction."
                },
                {
                    "pattern": r"\bfemale preferred\b|\bmale preferred\b",
                    "severity": "warning",
                    "message": "Potential preference based on sex; review context and applicable exemptions."
                }
            ]
        }

    def check_listing(self, text):

        if not isinstance(text, str):
            raise TypeError("Listing text must be a string.")

        findings = []

        for category, patterns in self.prohibited_patterns.items():

            for item in patterns:

                matches = re.finditer(
                    item["pattern"],
                    text,
                    re.IGNORECASE
                )

                for match in matches:

                    findings.append({
                        "category": category,
                        "pattern": match.group(),
                        "severity": item["severity"],
                        "message": item["message"],
                        "position": match.start()
                    })

        # Determine the overall compliance status.
        has_errors = any(
            finding["severity"] == "error"
            for finding in findings
        )

        needs_review = any(
            finding["severity"] in ["error", "warning"]
            for finding in findings
        )

        return {
            "compliant": not has_errors,
            "requires_review": needs_review,
            "violations": findings,
            "total_findings": len(findings)
        }


# Test the checker manually
if __name__ == "__main__":

    checker = ComplianceChecker()

    test_listing = (
        "Beautiful home in a quiet neighborhood. "
        "No children allowed. Perfect for singles. "
        "Features a wheelchair accessible entrance."
    )

    result = checker.check_listing(test_listing)

    print("\nFAIR HOUSING COMPLIANCE RESULTS")
    print("=" * 50)

    print("Compliant:", result["compliant"])
    print("Requires review:", result["requires_review"])
    print("Total findings:", result["total_findings"])

    for violation in result["violations"]:
        print("\nCategory:", violation["category"])
        print("Matched phrase:", violation["pattern"])
        print("Severity:", violation["severity"])
        print("Message:", violation["message"])
