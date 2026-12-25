
import asyncio
import getpass
import httpx

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

API_URL = "http://127.0.0.1:8000"
MCP_URL = "http://127.0.0.1:8001/mcp"


async def main():
    email = input("Enter your email: ")
    password = getpass.getpass("Enter your password: ")

    # STEP 1: LOGIN
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{API_URL}/api/auth/login",
            json={
                "email": email,
                "password": password
            }
        )

        print("\nLOGIN STATUS:", response.status_code)

        if response.status_code != 200:
            print("LOGIN FAILED:", response.text)
            return

        login_data = response.json()
        token = login_data.get("access_token") or login_data.get("token")

        if not token:
            print("Token not found in login response.")
            print("Response keys:", list(login_data.keys()))
            return

        print("LOGIN SUCCESSFUL!")

    # STEP 2: MCP CONNECTION
    headers = {
        "Authorization": f"Bearer {token}"
    }

    async with streamablehttp_client(
        MCP_URL,
        headers=headers
    ) as (read_stream, write_stream, _):

        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()

            print("\nMCP CONNECTION SUCCESSFUL!")

            # STEP 3: LIST AVAILABLE TOOLS
            print("\n=== AVAILABLE MCP TOOLS ===")

            tools = await session.list_tools()

            for tool in tools.tools:
                print("-", tool.name)

            actual_tools = {tool.name for tool in tools.tools}

            expected_tools = {
                "search_restaurants",
                "get_menu",
                "add_to_cart",
                "remove_from_cart",
                "view_cart",
                "preview_order",
                "place_order",
                "track_order",
                "cancel_order"
            }

            missing_tools = expected_tools - actual_tools
            extra_tools = actual_tools - expected_tools

            print("\nTOTAL TOOLS:", len(actual_tools))

            if not missing_tools:
                print("\nPASS: All 9 expected MCP tools are available!")
            else:
                print("\nFAIL: MISSING TOOLS:", sorted(missing_tools))

            if extra_tools:
                print("Additional tools:", sorted(extra_tools))

            # STEP 4: INVALID CONFIRMATION TEST
            print("\n=== INVALID CONFIRMATION TEST ===")

            try:
                result = await session.call_tool(
                    "place_order",
                    {
                        "confirmation_id": "INVALID_CONFIRMATION_1234567890"
                    }
                )

                print("Tool returned an error:", result.isError)

                if result.isError:
                    print("PASS: Invalid confirmation rejected.")
                else:
                    print("FAIL: Invalid confirmation was not rejected.")

            except Exception as error:
                print("TEST ERROR:", str(error))

            # STEP 5: UNAUTHORIZED REMOVE TEST
            print("\n=== REMOVE FROM CART PROTECTION TEST ===")

            try:
                result = await session.call_tool(
                    "remove_from_cart",
                    {
                        "dish_id": "D0003"
                    }
                )

                print("Tool returned an error:", result.isError)

                if result.isError:
                    print("PASS: Unauthorized removal rejected.")
                else:
                    print(
                        "FAIL: Unauthorized removal was not rejected."
                    )

            except Exception as error:
                print("TEST ERROR:", str(error))


if __name__ == "__main__":
    asyncio.run(main())
