
import json
import re
import uuid
import math
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
AUDIT_FILE = BASE_DIR / "agent_audit.jsonl"
MAX_ITERATIONS = 8

ORDERS = {
    1042: {
        "order_id": 1042,
        "customer_id": 5,
        "product": "Wireless Headphones",
        "amount": 79.99,
        "status": "DELIVERED",
        "days_since_delivery": 12
    }
}

CUSTOMERS = {
    5: {
        "customer_id": 5,
        "name": "Alex Morgan",
        "email": "alex.morgan@example.com"
    }
}

PENDING_APPROVALS = []


def get_order(order_id):
    order = ORDERS.get(order_id)
    if order is None:
        return {"found": False, "message": "Order not found", "final_answer": True}
    return {"found": True, **order}


def get_customer(customer_id):
    customer = CUSTOMERS.get(customer_id)
    if customer is None:
        return {"found": False, "message": "Customer not found"}
    return {"found": True, **customer}


def check_policy(order_id):
    order = ORDERS.get(order_id)
    if order is None:
        return {"eligible": False, "reason": "Order not found", "final_answer": True}

    eligible = order["status"] == "DELIVERED" and order["days_since_delivery"] <= 30

    if eligible:
        return {
            "eligible": True,
            "reason": "Order is within the 30-day refund policy",
            "max_refund": order["amount"]
        }

    return {
        "eligible": False,
        "reason": "Order does not meet refund policy conditions",
        "final_answer": True
    }


def draft_email(customer_id, text):
    customer = CUSTOMERS.get(customer_id)
    if customer is None:
        return {"status": "FAILED", "message": "Customer not found"}

    return {
        "status": "DRAFT_CREATED",
        "customer_id": customer_id,
        "email": customer["email"],
        "body": text
    }


def issue_refund(order_id, amount, approved=False):
    if not approved:
        return {
            "status": "PENDING APPROVAL",
            "message": "Refund requires human approval",
            "terminal": True
        }

    order = ORDERS.get(order_id)
    if order is None:
        return {"status": "FAILED", "message": "Order not found", "terminal": True}

    if amount <= 0 or amount > order["amount"]:
        return {"status": "FAILED", "message": "Invalid refund amount", "terminal": True}

    return {
        "status": "REFUNDED",
        "order_id": order_id,
        "amount": amount,
        "terminal": True
    }


TOOL_REGISTRY = {
    "get_order": {
        "function": get_order,
        "schema": {
            "type": "object",
            "properties": {"order_id": {"type": "integer"}},
            "required": ["order_id"],
            "additionalProperties": False
        },
        "risk_level": "READ",
        "requires_approval": False
    },
    "get_customer": {
        "function": get_customer,
        "schema": {
            "type": "object",
            "properties": {"customer_id": {"type": "integer"}},
            "required": ["customer_id"],
            "additionalProperties": False
        },
        "risk_level": "READ",
        "requires_approval": False
    },
    "check_policy": {
        "function": check_policy,
        "schema": {
            "type": "object",
            "properties": {"order_id": {"type": "integer"}},
            "required": ["order_id"],
            "additionalProperties": False
        },
        "risk_level": "READ",
        "requires_approval": False
    },
    "draft_email": {
        "function": draft_email,
        "schema": {
            "type": "object",
            "properties": {
                "customer_id": {"type": "integer"},
                "text": {"type": "string"}
            },
            "required": ["customer_id", "text"],
            "additionalProperties": False
        },
        "risk_level": "WRITE",
        "requires_approval": False
    },
    "issue_refund": {
        "function": issue_refund,
        "schema": {
            "type": "object",
            "properties": {
                "order_id": {"type": "integer"},
                "amount": {"type": "number"}
            },
            "required": ["order_id", "amount"],
            "additionalProperties": False
        },
        "risk_level": "WRITE",
        "requires_approval": True
    }
}


EMAIL_PATTERN = re.compile(
    r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b",
    re.IGNORECASE
)


def mask_emails(value):
    if isinstance(value, str):
        return EMAIL_PATTERN.sub("[EMAIL_MASKED]", value)

    if isinstance(value, dict):
        return {key: mask_emails(item) for key, item in value.items()}

    if isinstance(value, list):
        return [mask_emails(item) for item in value]

    return value


def estimate_tokens(data):
    text = json.dumps(data, ensure_ascii=False, default=str)
    return max(1, math.ceil(len(text) / 4))


def validate_arguments(tool_name, arguments):
    schema = TOOL_REGISTRY[tool_name]["schema"]
    properties = schema["properties"]

    if not isinstance(arguments, dict):
        raise ValueError("Arguments must be a dictionary")

    for field in schema["required"]:
        if field not in arguments:
            raise ValueError(f"Missing required field: {field}")

    if schema["additionalProperties"] is False:
        unknown = set(arguments) - set(properties)
        if unknown:
            raise ValueError(f"Unexpected arguments: {unknown}")

    for field, value in arguments.items():
        expected = properties[field]["type"]

        if expected == "integer":
            valid = isinstance(value, int) and not isinstance(value, bool)
        elif expected == "number":
            valid = isinstance(value, (int, float)) and not isinstance(value, bool)
        elif expected == "string":
            valid = isinstance(value, str)
        else:
            valid = False

        if not valid:
            raise ValueError(f"Invalid type for {field}")


def execute_tool(tool_name, arguments):
    if tool_name not in TOOL_REGISTRY:
        return {"error": "Unknown tool", "final_answer": True}

    tool = TOOL_REGISTRY[tool_name]

    try:
        validate_arguments(tool_name, arguments)
    except ValueError as error:
        return {"error": str(error), "final_answer": True}

    if tool["requires_approval"]:
        PENDING_APPROVALS.append({
            "tool": tool_name,
            "arguments": arguments,
            "risk_level": tool["risk_level"],
            "status": "PENDING APPROVAL"
        })
        return {
            "status": "PENDING APPROVAL",
            "message": "Financial action stopped for human approval",
            "terminal": True
        }

    return tool["function"](**arguments)


def write_audit_log(run_id, step, thought, action, action_input, observation):
    record = {
        "run_id": run_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "step": step,
        "thought": thought,
        "action": action,
        "action_input": action_input,
        "observation": observation
    }

    safe_record = mask_emails(record)
    safe_record["tokens"] = estimate_tokens(safe_record)

    with open(AUDIT_FILE, "a", encoding="utf-8") as file:
        file.write(json.dumps(safe_record, ensure_ascii=False) + "\n")

    return safe_record


def print_tool_registry():
    print("\nTOOL REGISTRY")
    for name, tool in TOOL_REGISTRY.items():
        print(f"\nTool: {name}")
        print("Schema:", json.dumps(tool["schema"]))
        print("Risk level:", tool["risk_level"])
        print("Approval required:", tool["requires_approval"])


def print_full_audit(run_id):
    print("\nFULL AUDIT TRAIL")
    entries = []

    if AUDIT_FILE.exists():
        with open(AUDIT_FILE, "r", encoding="utf-8") as file:
            for line in file:
                if line.strip():
                    entry = json.loads(line)
                    if entry["run_id"] == run_id:
                        entries.append(entry)

    print(json.dumps(entries, indent=4, ensure_ascii=False))
    print("\nAudit file:", AUDIT_FILE)


def run_agent(customer_id, order_id, max_iterations=MAX_ITERATIONS):
    run_id = "run_" + str(uuid.uuid4())
    max_iterations = min(max(1, max_iterations), MAX_ITERATIONS)

    print("\nCUSTOMER REFUND AGENT")
    print("Customer:", customer_id)
    print("Order:", order_id)
    print("Run ID:", run_id)
    print("Maximum iterations:", max_iterations)

    order = None
    policy = None
    final_answer = None
    stop_reason = None

    for step in range(1, max_iterations + 1):
        if order is None:
            action = "get_order"
            arguments = {"order_id": order_id}
            thought = "Retrieve order details and verify customer ownership."

        elif policy is None:
            action = "check_policy"
            arguments = {"order_id": order_id}
            thought = "Check whether the order meets the refund policy."

        elif policy["eligible"]:
            action = "issue_refund"
            arguments = {"order_id": order_id, "amount": order["amount"]}
            thought = "Request the eligible refund using the approval-controlled tool."

        else:
            final_answer = policy["reason"]
            stop_reason = "Final answer"
            break

        observation = execute_tool(action, arguments)

        write_audit_log(
            run_id,
            step,
            thought,
            action,
            arguments,
            observation
        )

        if action == "get_order":
            print(f"\nStep {step}: get_order({order_id})")
            print("Observation:", observation)

            if not observation.get("found"):
                final_answer = observation["message"]
                stop_reason = "Final answer"
                break

            if observation["customer_id"] != customer_id:
                final_answer = "Order does not belong to this customer."
                stop_reason = "Final answer"
                break

            order = observation

        elif action == "check_policy":
            print(f"\nStep {step}: check_policy({order_id})")
            print("Observation:", observation)
            policy = observation

            if not policy["eligible"]:
                final_answer = policy["reason"]
                stop_reason = "Final answer"
                break

        elif action == "issue_refund":
            print(f"\nStep {step}: issue_refund({order_id}, {arguments['amount']})")
            print("Observation:", observation)

            if observation.get("terminal"):
                final_answer = "Refund request is pending human approval. No refund has been issued."
                stop_reason = "Terminal tool signal"
                break

    else:
        final_answer = f"Agent stopped after {max_iterations} iterations."
        stop_reason = "Maximum iteration limit reached"

    print("\nAGENT STOPPED")
    print("Stop reason:", stop_reason)
    print("Final answer:", final_answer)

    print_full_audit(run_id)

    return {
        "run_id": run_id,
        "stop_reason": stop_reason,
        "final_answer": final_answer
    }


if __name__ == "__main__":
    print_tool_registry()

    print("\nEMAIL MASKING CHECK")
    print(mask_emails("Customer email: alex.morgan@example.com"))

    run_agent(customer_id=5, order_id=1042, max_iterations=8)
