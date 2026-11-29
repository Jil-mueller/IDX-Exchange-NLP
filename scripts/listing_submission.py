from compliance_checker import ComplianceChecker


class ListingSubmissionWorkflow:

    def __init__(self):
        self.checker = ComplianceChecker()

    def submit_listing(self, listing_id, description):

        print("\nPROCESSING LISTING")
        print("=" * 50)
        print("Listing ID:", listing_id)

        # Run the Fair Housing compliance check.
        result = self.checker.check_listing(description)

        # Separate findings by severity.
        errors = [
            finding for finding in result["violations"]
            if finding["severity"] == "error"
        ]

        warnings = [
            finding for finding in result["violations"]
            if finding["severity"] == "warning"
        ]

        # Determine the submission outcome.
        if errors:
            status = "BLOCKED"
            published = False

        elif warnings:
            status = "PENDING REVIEW"
            published = False

        else:
            status = "APPROVED"
            published = True

        # Display the findings.
        print("\nCompliance Status:", status)
        print("Published:", published)

        if result["violations"]:
            print("\nCompliance Findings:")

            for finding in result["violations"]:
                print(
                    f"- [{finding['severity'].upper()}] "
                    f"{finding['category']}: "
                    f"{finding['pattern']}"
                )

        else:
            print("\nNo compliance concerns detected.")

        return {
            "listing_id": listing_id,
            "status": status,
            "published": published,
            "compliance_result": result
        }


# Demonstrate the submission workflow.
if __name__ == "__main__":

    workflow = ListingSubmissionWorkflow()

    # Example 1: Listing with an explicit restriction.
    listing_1 = workflow.submit_listing(
        "LISTING001",
        "Beautiful home with a large backyard. No children allowed."
    )

    # Example 2: Listing with language requiring review.
    listing_2 = workflow.submit_listing(
        "LISTING002",
        "Beautiful home, perfect for singles."
    )

    # Example 3: Neutral listing description.
    listing_3 = workflow.submit_listing(
        "LISTING003",
        "Recently renovated home with three bedrooms, "
        "a large kitchen, and a fenced backyard."
    )

    # Summary of all submissions.
    print("\n\nSUBMISSION SUMMARY")
    print("=" * 50)

    for listing in [listing_1, listing_2, listing_3]:
        print(
            listing["listing_id"],
            "->",
            listing["status"]
        )
