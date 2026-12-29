
import asyncio
import time

ROUTING_TESTS = [
    {
        "request": "I want a refund for my damaged product",
        "expected": "refund"
    },
    {
        "request": "Please return my payment for order 1042",
        "expected": "refund"
    },
    {
        "request": "How can I get my money back?",
        "expected": "refund"
    },
    {
        "request": "Where is my order 1042?",
        "expected": "order-status"
    },
    {
        "request": "Track my package delivery",
        "expected": "order-status"
    },
    {
        "request": "When will my product arrive?",
        "expected": "order-status"
    },
    {
        "request": "What are your business hours?",
        "expected": "general-info"
    },
    {
        "request": "Tell me about your company",
        "expected": "general-info"
    },
    {
        "request": "How can I contact customer support?",
        "expected": "general-info"
    }
]


def classify_request(request):
    text = request.lower()

    refund_keywords = [
        "refund", "return my payment", "money back",
        "return payment", "get my money"
    ]

    order_keywords = [
        "order", "track", "package", "delivery",
        "arrive", "shipping"
    ]

    if any(keyword in text for keyword in refund_keywords):
        return "refund"

    if any(keyword in text for keyword in order_keywords):
        return "order-status"

    return "general-info"


def refund_agent(request):
    return {
        "agent": "Refund Specialist",
        "response": (
            "I can help with your refund request. "
            "The request will be checked against the refund policy."
        )
    }


def order_status_agent(request):
    return {
        "agent": "Order Status Specialist",
        "response": (
            "I can help track your order. "
            "Please provide your order ID to check its delivery status."
        )
    }


def general_info_agent(request):
    return {
        "agent": "General Information Specialist",
        "response": (
            "I can help with company information, "
            "business hours and customer support."
        )
    }


SPECIALIST_AGENTS = {
    "refund": refund_agent,
    "order-status": order_status_agent,
    "general-info": general_info_agent
}


def router(request):
    selected_agent = classify_request(request)
    response = SPECIALIST_AGENTS[selected_agent](request)

    return selected_agent, response


def test_routing():
    print("\n========== ROUTER TESTING ==========")

    correct = 0

    for number, test in enumerate(ROUTING_TESTS, start=1):
        selected, response = router(test["request"])

        passed = selected == test["expected"]

        if passed:
            correct += 1

        print(f"\nTest {number}")
        print("Request:", test["request"])
        print("Expected:", test["expected"])
        print("Selected:", selected)
        print("Result:", "PASS" if passed else "FAIL")
        print("Agent:", response["agent"])

    total = len(ROUTING_TESTS)
    accuracy = (correct / total) * 100

    print("\n========== ROUTING ACCURACY ==========")
    print(f"Correct routes: {correct}/{total}")
    print(f"Accuracy: {accuracy:.2f}%")

    return correct, total


async def check_order_status():
    await asyncio.sleep(1)

    return {
        "task": "Order Status Check",
        "result": "Order 1042 is in transit."
    }


async def check_refund_policy():
    await asyncio.sleep(1)

    return {
        "task": "Refund Policy Check",
        "result": "Refunds can be requested within 30 days."
    }


async def orchestrator():
    print("\n========== PARALLEL SUB-AGENTS ==========")

    start_time = time.perf_counter()

    order_result, policy_result = await asyncio.gather(
        check_order_status(),
        check_refund_policy()
    )

    elapsed = time.perf_counter() - start_time

    print("\nSub-agent 1:", order_result)
    print("Sub-agent 2:", policy_result)

    final_answer = (
        "Combined Answer: "
        + order_result["result"]
        + " "
        + policy_result["result"]
    )

    print("\n========== AGGREGATED ANSWER ==========")
    print(final_answer)
    print(f"Parallel execution time: {elapsed:.2f} seconds")


def explain_multi_agent_design():
    print("\n========== MULTI-AGENT DESIGN ==========")

    explanation = [
        "1. The orchestrator receives the user's request.",
        "2. The router identifies the correct specialist agent.",
        "3. The refund agent handles refund-related requests.",
        "4. The order-status agent handles tracking requests.",
        "5. The general-info agent handles general questions.",
        "6. Parallel sub-agents are useful for independent tasks; "
        "this design is worthwhile for complex systems needing "
        "specialization, scalability and faster execution."
    ]

    for line in explanation:
        print(line)


async def main():
    test_routing()

    await orchestrator()

    explain_multi_agent_design()

    print("\n========== TASK 4 COMPLETED ==========")


if __name__ == "__main__":
    asyncio.run(main())
