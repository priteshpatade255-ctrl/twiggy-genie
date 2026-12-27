
import os
import httpx
from mcp.server.fastmcp import FastMCP, Context
from mcp.server.transport_security import TransportSecuritySettings

# Local backend API
API_BASE_URL = os.getenv(
    "API_BASE_URL",
    "http://127.0.0.1:8000"
).rstrip("/")

mcp = FastMCP(
    "Twiggy Genie",
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=[
            "twiggy-genie-mcp-8a2f.onrender.com",
            "127.0.0.1:8001",
            "localhost:8001"
        ],
        allowed_origins=[
            "https://twiggy-genie-mcp-8a2f.onrender.com",
            "http://127.0.0.1:8001",
            "http://localhost:8001"
        ]
    )
)

mcp.settings.host = "0.0.0.0"
mcp.settings.port = int(os.environ.get("PORT", 8001))
mcp.settings.streamable_http_path = "/mcp"


def get_auth_headers(ctx: Context):
    """Get the user's Bearer token from the MCP HTTP request."""
    request = ctx.request_context.request

    if request is None:
        raise ValueError("HTTP request context is missing.")

    authorization = request.headers.get("authorization")

    if not authorization or not authorization.startswith("Bearer "):
        raise ValueError("Valid Bearer token is required.")

    return {"Authorization": authorization}


async def api_request(method: str, path: str, ctx: Context, **kwargs):
    """Send authenticated requests to Twiggy Commerce API."""
    headers = get_auth_headers(ctx)

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.request(
            method,
            f"{API_BASE_URL}{path}",
            headers=headers,
            **kwargs
        )

    if response.status_code >= 400:
        raise ValueError(
            f"Commerce API error ({response.status_code}): {response.text}"
        )

    return response.json()


@mcp.tool()
async def search_restaurants(
    ctx: Context,
    city: str = "",
    cuisine: str = "",
    min_rating: float = 0,
    max_price: int = 0,
    veg_type: str = "",
    jain_friendly: bool = False
):
    """Search restaurants using city, cuisine, rating, price and diet filters."""
    params = {}

    if city:
        params["city"] = city
    if cuisine:
        params["cuisine"] = cuisine
    if min_rating:
        params["min_rating"] = min_rating
    if max_price:
        params["max_price"] = max_price
    if veg_type:
        params["veg_type"] = veg_type
    if jain_friendly:
        params["jain_friendly"] = True

    return await api_request(
        "GET",
        "/api/restaurants",
        ctx,
        params=params
    )


@mcp.tool()
async def get_menu(ctx: Context, restaurant_id: str):
    """Get the menu of a restaurant."""
    return await api_request(
        "GET",
        f"/api/restaurants/{restaurant_id}/menu",
        ctx
    )


@mcp.tool()
async def get_profile(ctx: Context):
    """Get the authenticated user's profile and delivery address."""
    return await api_request(
        "GET",
        "/api/profile",
        ctx
    )


@mcp.tool()
async def add_to_cart(
    ctx: Context,
    dish_id: str,
    quantity: int = 1
):
    """
    Add a dish only if it satisfies the user's dietary and allergen restrictions.
    Backend validates restrictions before adding the dish.
    Expected safety rejections are returned as normal results, not technical errors.
    """
    if quantity < 1:
        raise ValueError("Quantity must be at least 1.")

    try:
        result = await api_request(
            "POST",
            "/api/cart/add",
            ctx,
            json={
                "dish_id": dish_id,
                "quantity": quantity
            }
        )

        return {
            "added": True,
            "message": "Dish added to cart successfully.",
            "result": result
        }

    except ValueError as error:
        error_text = str(error).lower()

        expected_rejections = [
            "dish contains your allergen",
            "violates",
            "not jain friendly",
            "restaurant is closed"
        ]

        if (
            "commerce api error (400)" in error_text
            and any(reason in error_text for reason in expected_rejections)
        ):
            return {
                "added": False,
                "message": "Dish was not added to cart because it violates a safety or dietary restriction.",
                "reason": str(error)
            }

        raise


@mcp.tool()
async def remove_from_cart(
    ctx: Context,
    dish_id: str
):
    """
    REMOVE an existing item from the user's cart.
    IMPORTANT:
    - Use this tool whenever the user says remove, delete,
      or take out an item from the cart.
    - NEVER call add_to_cart when the user asks to remove an item.
    - First identify the correct dish_id from view_cart.
    """
    return await api_request(
        "DELETE",
        f"/api/cart/item/{dish_id}",
        ctx
    )


@mcp.tool()
async def view_cart(ctx: Context):
    """View the current user's shopping cart."""
    return await api_request(
        "GET",
        "/api/cart",
        ctx
    )


@mcp.tool()
async def preview_order(ctx: Context):
    """Preview the current cart without changing any cart items."""
    return await api_request(
        "POST",
        "/api/orders/preview",
        ctx
    )


@mcp.tool()
async def place_order(
    ctx: Context,
    confirmation_id: str
):
    """Place an order using a valid, unexpired preview confirmation ID."""
    if not confirmation_id.strip():
        raise ValueError("A valid confirmation ID is required.")

    return await api_request(
        "POST",
        "/api/orders/place",
        ctx,
        json={
            "confirmation_id": confirmation_id
        }
    )


@mcp.tool()
async def track_order(ctx: Context, order_id: int):
    """Track the status of the user's order."""
    return await api_request(
        "GET",
        f"/api/orders/{order_id}/track",
        ctx
    )


@mcp.tool()
async def cancel_order(ctx: Context, order_id: int):
    """Cancel an order if its current status allows cancellation."""
    return await api_request(
        "POST",
        f"/api/orders/{order_id}/cancel",
        ctx
    )


if __name__ == "__main__":
    print("Starting Twiggy Genie MCP Server...")
    print("Backend API: http://127.0.0.1:8000")
    print("MCP endpoint: http://127.0.0.1:8001/mcp")
    mcp.run(transport="streamable-http")
