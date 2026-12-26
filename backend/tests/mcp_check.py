"""End-to-end check against a running server: python backend/tests/mcp_check.py [base_url]"""
import asyncio
import sys

import httpx
import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"


async def main():
    profile = {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}
    token = httpx.post(f"{BASE}/api/eval/token", json=profile, timeout=60).json()["token"]
    assert httpx.post(f"{BASE}/mcp", json={}, timeout=60).status_code == 401
    async with httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"}, timeout=60) as http:
        async with Client(streamable_http_client(f"{BASE}/mcp", http_client=http)) as client:
            tools = (await client.list_tools()).tools
            print("tools:", [t.name for t in tools], "| typed outputs:", all(t.output_schema for t in tools))
            for name, args in [("get_menu", {"restaurant_id": "R001"}),
                               ("add_to_cart", {"dish_id": "D0001"}),
                               ("place_order", {"confirmation_id": "made-up"}),
                               ("preview_order", {})]:
                result = await client.call_tool(name, args)
                print(name, "error" if result.is_error else "ok", result.content[0].text[:110].replace("\n", " "))
            placed = await client.call_tool(
                "place_order", {"confirmation_id": result.structured_content["confirmation_id"]})
            print("place_order", placed.is_error, placed.structured_content)


asyncio.run(main())
