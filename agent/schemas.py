"""
Structured output schemas for the AI Merchant Revenue Assurance Agent.

The schema standardizes AI investigation results into JSON.
"""

from typing import Any


INVESTIGATION_SCHEMA = {
    "type": "object",
    "properties": {
        "order_id": {
            "type": "string",
            "description": "Unique order identifier."
        },
        "summary": {
            "type": "string",
            "description": "Short summary of the order situation."
        },
        "order_status": {
            "type": "string",
            "enum": [
                "matched",
                "unmatched",
                "pending",
                "overdue",
                "exception",
                "unknown"
            ]
        },
        "root_cause": {
            "type": "string",
            "description": "Identified or suspected root cause."
        },
        "root_cause_confidence": {
            "type": "string",
            "enum": ["high", "medium", "low", "unknown"]
        },
        "evidence": {
            "type": "array",
            "items": {
                "type": "string"
            },
            "description": "Evidence supporting the investigation."
        },
        "customer_money_risk": {
            "type": "string",
            "enum": ["high", "medium", "low", "none", "unknown"]
        },
        "recommended_actions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string"
                    },
                    "reason": {
                        "type": "string"
                    },
                    "responsible_party": {
                        "type": "string"
                    },
                    "requires_approval": {
                        "type": "boolean"
                    }
                },
                "required": [
                    "action",
                    "reason",
                    "responsible_party",
                    "requires_approval"
                ],
                "additionalProperties": False
            }
        },
        "missing_information": {
            "type": "array",
            "items": {
                "type": "string"
            }
        },
        "investigation_status": {
            "type": "string",
            "enum": ["completed", "incomplete", "needs_review"]
        }
    },
    "required": [
        "order_id",
        "summary",
        "order_status",
        "root_cause",
        "root_cause_confidence",
        "evidence",
        "customer_money_risk",
        "recommended_actions",
        "missing_information",
        "investigation_status"
    ],
    "additionalProperties": False
}


def validate_investigation_result(data: dict[str, Any]) -> bool:
    """
    Validate the basic structure of an AI investigation result.
    Returns True if valid, otherwise raises ValueError.
    """

    required_fields = INVESTIGATION_SCHEMA["required"]

    if not isinstance(data, dict):
        raise ValueError("Investigation result must be a dictionary.")

    missing_fields = [
        field for field in required_fields
        if field not in data
    ]

    if missing_fields:
        raise ValueError(
            f"Missing required fields: {missing_fields}"
        )

    if not isinstance(data["order_id"], str):
        raise ValueError("order_id must be a string.")

    if not isinstance(data["evidence"], list):
        raise ValueError("evidence must be a list.")

    if not isinstance(data["recommended_actions"], list):
        raise ValueError("recommended_actions must be a list.")

    if not isinstance(data["missing_information"], list):
        raise ValueError("missing_information must be a list.")

    allowed_risks = ["high", "medium", "low", "none", "unknown"]

    if data["customer_money_risk"] not in allowed_risks:
        raise ValueError("Invalid customer_money_risk value.")

    allowed_statuses = [
        "matched",
        "unmatched",
        "pending",
        "overdue",
        "exception",
        "unknown"
    ]

    if data["order_status"] not in allowed_statuses:
        raise ValueError("Invalid order_status value.")

    return True
