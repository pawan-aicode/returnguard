
"""Synthetic demonstration policies for ReturnGuard.

These are invented examples for development, not real company policies.
"""

DEMO_POLICIES = [
    {
        "id": "POL-001",
        "topic": "Damaged, wrong or expired products",
        "text": (
            "DEMO POLICY: Customers reporting a damaged, defective, wrong or expired product "
            "should provide an explanation of the problem and, where required, "
            "supporting evidence such as photographs. Eligible claims submitted "
            "within the applicable return window may qualify for a refund or "
            "replacement. Claims requiring evidence or additional verification "
            "must be reviewed before a final decision."
        ),
    },
    {
        "id": "POL-002",
        "topic": "Missing deliveries",
        "text": (
            "DEMO POLICY: If an order is marked as delivered but the customer "
            "reports that it was not received, delivery information should be "
            "checked before deciding the claim. The customer may be asked to "
            "confirm the delivery address and check with household members or "
            "the delivery location. Unresolved claims require human review."
        ),
    },
    {
        "id": "POL-003",
        "topic": "Return window",
        "text": (
            "DEMO POLICY: The standard return window in this example is "
            "30 calendar days from purchase. Requests submitted more than "
            "30 days after purchase are outside this example's standard "
            "return window and should not be marked eligible under that rule. "
            "Exceptions, if any, require an authorized human decision."
        ),
    },
    {
        "id": "POL-004",
        "topic": "High-value refunds",
        "text": (
            "DEMO POLICY: Refund requests of 5000 currency units or more "
            "require manual review in this example. This threshold is a "
            "demonstration rule, not a universal industry standard. The system "
            "must not treat a generated AI explanation as refund authorization."
        ),
    },
    {
        "id": "POL-005",
        "topic": "Previous refund history",
        "text": (
            "DEMO POLICY: Three or more previous refunds trigger manual review "
            "in this example. Previous refund history alone does not prove "
            "fraud or misconduct. An authorized reviewer should examine the "
            "available evidence before making a final decision."
        ),
    },
]
