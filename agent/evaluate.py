
import json
import csv
import time
from pathlib import Path

import httpx


# ==========================================
# CONFIGURATION
# ==========================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent
INTENTS_FILE = PROJECT_ROOT / "dataset" / "intents.json"

API_BASE_URL = "http://127.0.0.1:8000"
EVAL_TOKEN_URL = f"{API_BASE_URL}/api/eval/token"
CHAT_URL = f"{API_BASE_URL}/api/chat/stream"

TOTAL_TESTS = 25
TIMEOUT = 180

# Gemini Free Tier: safe cooldown between tests
COOLDOWN_SECONDS = 65
MAX_RATE_LIMIT_RETRIES = 2


# ==========================================
# LOAD INTENTS
# ==========================================

def load_intents():
    if not INTENTS_FILE.exists():
        raise FileNotFoundError(
            f"Intents file not found: {INTENTS_FILE}"
        )

    with open(INTENTS_FILE, "r", encoding="utf-8") as file:
        data = json.load(file)

    if isinstance(data, dict):
        intents = data.get("intents", [])
    elif isinstance(data, list):
        intents = data
    else:
        raise ValueError("Invalid intents.json format")

    if not intents:
        raise ValueError("No intents found in intents.json")

    return intents[:TOTAL_TESTS]


# ==========================================
# RATE LIMIT DETECTION
# ==========================================

def is_rate_limit_error(error):
    message = str(error).lower()

    indicators = [
        "429",
        "resource_exhausted",
        "quota exceeded",
        "rate limit",
        "requests per minute",
        "too many requests"
    ]

    return any(item in message for item in indicators)


def wait_for_cooldown(reason=""):
    print(
        f"\nGemini cooldown: waiting {COOLDOWN_SECONDS} seconds..."
    )

    if reason:
        print(f"Reason: {reason}")

    for remaining in range(COOLDOWN_SECONDS, 0, -1):
        print(
            f"\rNext test in {remaining:02d} seconds ",
            end="",
            flush=True
        )
        time.sleep(1)

    print("\nCooldown completed.\n")


# ==========================================
# CREATE EVALUATION USER
# ==========================================

def create_eval_token(client, profile):
    payload = {
        "diet": profile.get("diet", "veg"),
        "allergens": profile.get("allergens", []),
        "city": profile.get("city", "Mumbai"),
        "budget": profile.get("budget", 500)
    }

    response = client.post(
        EVAL_TOKEN_URL,
        json=payload
    )

    response.raise_for_status()

    result = response.json()
    token = result.get("token")

    if not token:
        raise ValueError("Evaluation token was not returned")

    return token


# ==========================================
# READ STREAMING CHAT RESPONSE
# ==========================================

def run_chat_test(client, token, prompt):
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "text/event-stream"
    }

    payload = {
        "message": prompt,
        "history": []
    }

    assistant_text = []
    tool_events = []
    errors = []
    event_count = 0

    start_time = time.time()

    with client.stream(
        "POST",
        CHAT_URL,
        headers=headers,
        json=payload,
        timeout=TIMEOUT
    ) as response:

        response.raise_for_status()

        for line in response.iter_lines():

            if not line or not line.startswith("data:"):
                continue

            raw_data = line[5:].strip()

            if not raw_data:
                continue

            try:
                event = json.loads(raw_data)
            except json.JSONDecodeError:
                continue

            event_count += 1

            event_type = str(
                event.get("type", "")
            ).lower()

            if event_type == "text":
                text_value = (
                    event.get("text")
                    or event.get("content")
                    or event.get("message")
                    or ""
                )

                if text_value:
                    assistant_text.append(str(text_value))

            elif event_type == "tool":
                tool_events.append(event)

                status = str(
                    event.get("status", "")
                ).lower()

                if status in ("error", "failed"):
                    errors.append(str(event))

            elif event_type == "error":
                errors.append(
                    event.get(
                        "message",
                        "Unknown streaming error"
                    )
                )

    elapsed = round(time.time() - start_time, 2)

    final_text = "\n".join(assistant_text).strip()

    if not final_text:
        errors.append("No assistant text received")

    return {
        "response": final_text,
        "tool_calls": len(tool_events),
        "errors": errors,
        "latency": elapsed,
        "event_count": event_count
    }


# ==========================================
# RUN ONE TEST WITH SAFE RETRY
# ==========================================

def execute_test(client, token, prompt):

    for attempt in range(MAX_RATE_LIMIT_RETRIES + 1):

        try:
            result = run_chat_test(
                client,
                token,
                prompt
            )

            error_text = "; ".join(result["errors"])

            # Retry only if no tool event occurred.
            # This avoids repeating an order/cart action.
            if (
                is_rate_limit_error(error_text)
                and result["tool_calls"] == 0
                and attempt < MAX_RATE_LIMIT_RETRIES
            ):
                print(
                    "\n429 quota error detected. "
                    "No tool action was recorded."
                )

                wait_for_cooldown("429 quota retry")
                continue

            return result

        except httpx.HTTPStatusError as error:

            status_code = error.response.status_code

            if (
                status_code == 429
                and attempt < MAX_RATE_LIMIT_RETRIES
            ):
                print(
                    "\nHTTP 429 detected. "
                    "Waiting before retry..."
                )

                wait_for_cooldown("HTTP 429")
                continue

            raise

    raise RuntimeError("Maximum rate-limit retries reached")


# ==========================================
# MAIN EVALUATION
# ==========================================

def main():

    print("\n===================================")
    print("       TWIGGY GENIE EVALUATION")
    print("===================================\n")

    try:
        intents = load_intents()

    except Exception as error:
        print(f"Could not load intents: {error}")
        return

    print(f"Total tests selected: {len(intents)}")
    print(f"Cooldown between tests: {COOLDOWN_SECONDS} seconds")
    print("Starting evaluation...\n")

    results = []

    with httpx.Client() as client:

        for index, intent in enumerate(intents, start=1):

            intent_id = intent.get("id", index)
            prompt = intent.get("text", "")
            profile = intent.get("profile", {})

            print(
                f"\n---------- TEST {intent_id} "
                f"({index}/{len(intents)}) ----------"
            )

            if not prompt:

                result = {
                    "id": intent_id,
                    "prompt": "",
                    "status": "FAIL",
                    "response": "",
                    "tool_calls": 0,
                    "latency": 0,
                    "error": "Intent text is missing"
                }

                results.append(result)
                print("Result: FAIL | Missing prompt")
                continue

            try:
                token = create_eval_token(
                    client,
                    profile
                )

                test_result = execute_test(
                    client,
                    token,
                    prompt
                )

                passed = (
                    len(test_result["errors"]) == 0
                )

                status = "PASS" if passed else "FAIL"

                error_text = "; ".join(
                    test_result["errors"]
                )

                result = {
                    "id": intent_id,
                    "prompt": prompt,
                    "status": status,
                    "response": test_result["response"],
                    "tool_calls": test_result["tool_calls"],
                    "latency": test_result["latency"],
                    "error": error_text
                }

                results.append(result)

                print(
                    f"Result: {status} | "
                    f"Time: {test_result['latency']} sec | "
                    f"Tools: {test_result['tool_calls']}"
                )

                if error_text:
                    print(f"Error: {error_text}")

            except Exception as error:

                result = {
                    "id": intent_id,
                    "prompt": prompt,
                    "status": "FAIL",
                    "response": "",
                    "tool_calls": 0,
                    "latency": 0,
                    "error": str(error)
                }

                results.append(result)

                print(
                    f"Result: FAIL | Error: {error}"
                )

            # Cooldown after each test to reduce
            # Gemini Free Tier request-per-minute errors.
            if index < len(intents):
                wait_for_cooldown("Between evaluation tests")

    # ======================================
    # SUMMARY
    # ======================================

    total = len(results)

    passed = sum(
        1 for result in results
        if result["status"] == "PASS"
    )

    failed = total - passed

    average_time = (
        sum(result["latency"] for result in results) / total
        if total else 0
    )

    average_tools = (
        sum(result["tool_calls"] for result in results) / total
        if total else 0
    )

    success_rate = (
        (passed / total) * 100
        if total else 0
    )

    print("\n===================================")
    print("         EVALUATION SUMMARY")
    print("===================================")
    print(f"Total Tests : {total}")
    print(f"Passed      : {passed}")
    print(f"Failed      : {failed}")
    print(f"Success Rate: {success_rate:.1f}%")
    print(f"Average Time: {average_time:.2f} sec")
    print(f"Average Tool Calls: {average_tools:.2f}")

    # ======================================
    # SAVE JSON REPORT
    # ======================================

    report = {
        "project": "Twiggy Genie",
        "evaluation_type": "Technical streaming evaluation",
        "total_tests": total,
        "passed": passed,
        "failed": failed,
        "success_rate": round(success_rate, 2),
        "average_latency_seconds": round(average_time, 2),
        "average_tool_calls": round(average_tools, 2),
        "results": results
    }

    report_path = PROJECT_ROOT / "evaluation_report.json"

    with open(
        report_path,
        "w",
        encoding="utf-8"
    ) as file:
        json.dump(
            report,
            file,
            indent=4,
            ensure_ascii=False
        )

    # ======================================
    # SAVE CSV REPORT
    # ======================================

    csv_path = PROJECT_ROOT / "evaluation_results.csv"

    with open(
        csv_path,
        "w",
        newline="",
        encoding="utf-8-sig"
    ) as file:

        fieldnames = [
            "id",
            "prompt",
            "status",
            "response",
            "tool_calls",
            "latency",
            "error"
        ]

        writer = csv.DictWriter(
            file,
            fieldnames=fieldnames
        )

        writer.writeheader()
        writer.writerows(results)

    print("\nReports saved:")
    print(f"- {report_path}")
    print(f"- {csv_path}")

    print(
        "\nNote: PASS means the streaming request returned "
        "assistant text without a reported stream/tool error. "
        "It does not prove diet, allergen, budget, or "
        "confirmation requirements were satisfied."
    )


if __name__ == "__main__":
    main()
