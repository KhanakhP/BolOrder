"""BolOrder tools over MCP (official Python SDK 2.x, where FastMCP is now MCPServer).

Run over stdio:            python mcp_server/server.py
Run over streamable HTTP:  python mcp_server/server.py --http --port 8765

Any MCP client (Claude Desktop, an IDE agent, your own LangGraph agent) can then search
the catalog, quote lines and create drafts. confirm_order still refuses unless the
retailer pressed Confirm in Telegram; add_alias is only exposed with --owner-tools.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mcp.server import MCPServer  # noqa: E402

from bolorder import tools  # noqa: E402
from bolorder.tools import Services  # noqa: E402

INSTRUCTIONS = (
    "Order desk tools for a fictional FMCG distributor. Search the catalog before quoting; "
    "quantities use units like peti (case), darjan (dozen), packet (unit), ladi (strip), "
    "kilo. Orders are confirmed only after the retailer presses Confirm in Telegram."
)


def create_server(svc: Services, owner_tools: bool = False) -> MCPServer:
    server = MCPServer("bolorder", instructions=INSTRUCTIONS)

    @server.tool()
    def search_catalog(mention: str, retailer_id: str | None = None, k: int = 5) -> list[dict]:
        """Ranked catalog products for a spoken mention (Hindi, Gujarati, English, any script)."""
        return tools.search_catalog(svc, mention, retailer_id, k)

    @server.tool()
    def get_product(sku: str) -> dict:
        """Full details of one product."""
        return tools.get_product(svc, sku)

    @server.tool()
    def get_stock(sku: str) -> dict:
        """Units available now and the next restock date."""
        return tools.get_stock(svc, sku)

    @server.tool()
    def quote_line(sku: str, qty: float, unit: str, retailer_id: str) -> dict:
        """Price a line with the retailer's tier and active schemes."""
        return tools.quote_line(svc, sku, qty, unit, retailer_id)

    @server.tool()
    def get_credit_status(retailer_id: str) -> dict:
        """Credit limit, outstanding amount and available credit."""
        return tools.get_credit_status(svc, retailer_id)

    @server.tool()
    def get_last_order(retailer_id: str) -> dict:
        """The retailer's most recent confirmed order."""
        return tools.get_last_order(svc, retailer_id)

    @server.tool()
    def search_documents(query: str, k: int = 3) -> list[dict]:
        """Search the scheme circulars; each hit names its file and page."""
        return tools.search_documents(svc, query, k)

    @server.tool()
    def create_draft_order(retailer_id: str, lines: list[dict]) -> dict:
        """Create a draft from priced lines returned by quote_line."""
        return tools.create_draft_order(svc, retailer_id, lines)

    @server.tool()
    def request_owner_approval(draft_id: str, reason: str) -> dict:
        """Send a draft to the owner for approval."""
        return tools.request_owner_approval(svc, draft_id, reason)

    @server.tool()
    def confirm_order(draft_id: str) -> dict:
        """Confirm a draft. Refused unless the retailer pressed Confirm (and, for exceptions,
        the owner approved)."""
        return tools.confirm_order(svc, draft_id)

    @server.tool()
    def generate_invoice(order_id: str) -> dict:
        """Create the invoice PDF for a confirmed order."""
        return tools.generate_invoice(svc, order_id)

    if owner_tools:
        @server.tool()
        def add_alias(alias_text: str, sku: str, retailer_id: str | None = None) -> dict:
            """Teach the matcher a new name for a product (owner only)."""
            return tools.add_alias(svc, alias_text, sku, retailer_id)

    return server


def main() -> None:
    from bolorder.runtime import build_services

    ap = argparse.ArgumentParser()
    ap.add_argument("--http", action="store_true")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--owner-tools", action="store_true")
    args = ap.parse_args()
    server = create_server(build_services(), owner_tools=args.owner_tools)
    if args.http:
        server.run(transport="streamable-http", port=args.port)
    else:
        server.run()


if __name__ == "__main__":
    main()
