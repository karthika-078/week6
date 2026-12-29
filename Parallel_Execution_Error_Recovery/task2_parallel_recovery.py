
import asyncio
import random
import time

MAX_RETRIES = 2

ORDERS = {
    1042: {
        "order_id": 1042,
        "customer_id": 5,
        "product": "Wireless Headphones",
        "amount": 79.99,
        "status": "DELIVERED"
    }
}

CUSTOMERS = {
    5: {
        "customer_id": 5,
        "name": "Alex Morgan",
        "email": "alex.morgan@example.com"
    }
}


async def get_order(order_id):
    await asyncio.sleep(1)

    if random.random() < 0.30:
        raise TimeoutError("timeout")

    order = ORDERS.get(order_id)

    if order is None:
        raise ValueError("Order not found")

    return order


async def get_customer(customer_id):
    await asyncio.sleep(1)

    customer = CUSTOMERS.get(customer_id)

    if customer is None:
        raise ValueError("Customer not found")

    return customer


async def check_policy(order_id):
    await asyncio.sleep(1)

    order = ORDERS.get(order_id)

    if order is None:
        raise ValueError("Order not found")

    eligible = (
        order["status"] == "DELIVERED"
    )

    return {
        "eligible": eligible,
        "reason": "Order is eligible" if eligible else "Order is not eligible"
    }


async def safe_tool_call(tool_name, tool_function, *args):
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            result = await tool_function(*args)
            return {
                "tool": tool_name,
                "status": "SUCCESS",
                "observation": result,
                "attempts": attempt
            }

        except Exception as error:
            error_message = str(error)

            print(f"Tool failed: {error_message}")

            observation = {
                "error": error_message,
                "tool": tool_name,
                "attempt": attempt
            }

            if attempt < MAX_RETRIES:
                print(f"Retry {attempt} for {tool_name}")
                await asyncio.sleep(0.1)
            else:
                print(f"{tool_name} failed after {MAX_RETRIES} attempts")

                return {
                    "tool": tool_name,
                    "status": "FAILED",
                    "observation": observation,
                    "attempts": attempt
                }


async def run_parallel():
    print("\nPARALLEL EXECUTION")

    results = await asyncio.gather(
        safe_tool_call("get_order", get_order, 1042),
        safe_tool_call("get_customer", get_customer, 5),
        safe_tool_call("check_policy", check_policy, 1042)
    )

    for result in results:
        print(f"\nTool: {result['tool']}")
        print("Status:", result["status"])
        print("Observation:", result["observation"])
        print("Attempts:", result["attempts"])

    return results


async def compare_execution_time():
    print("\nEXECUTION TIME COMPARISON")

    start = time.perf_counter()

    await get_customer(5)
    await check_policy(1042)
    await get_order(1042)

    sequential_time = time.perf_counter() - start

    start = time.perf_counter()

    await asyncio.gather(
        get_order(1042),
        get_customer(5),
        check_policy(1042)
    )

    parallel_time = time.perf_counter() - start

    print(
        f"Sequential {sequential_time:.1f} s | "
        f"Parallel {parallel_time:.1f} s"
    )


async def main():
    print("=" * 50)
    print("TASK 2: PARALLEL EXECUTION AND ERROR RECOVERY")
    print("=" * 50)

    await compare_execution_time()

    print("\nRUNNING AGENT 3 TIMES")

    for run_number in range(1, 4):
        print("\n" + "=" * 40)
        print(f"AGENT RUN {run_number}")
        print("=" * 40)

        try:
            results = await run_parallel()

            successful = all(
                result["status"] == "SUCCESS"
                for result in results
            )

            if successful:
                print(f"\nRun {run_number}: Agent completed successfully")
            else:
                print(f"\nRun {run_number}: Agent handled tool failure safely")

        except Exception as error:
            print(f"Run {run_number}: Unexpected error handled: {error}")

    print("\nALL 3 RUNS FINISHED")
    print("Agent never crashed.")


if __name__ == "__main__":
    asyncio.run(main())
