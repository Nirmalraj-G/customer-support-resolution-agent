# RelayStore: local storefront update

This is a separate copy of public commit 43227b2, with storefront changes only. Do not overwrite your other RelayStore folders. Nothing in this package is connected to live customers, payments, or staff.

## Run the storefront on Windows

Extract the ZIP. Open PowerShell in the extracted RelayStore-Local-Fix folder and run:

    uv run --python 3.12 --with langgraph==1.2.22 --with pydantic==2.14.3 python shop.py

Visit http://127.0.0.1:8765. If an earlier storefront is running on port 8765, stop it with Ctrl+C first. The storefront does not need Ollama or the Streamlit dashboard.

## Test a shopper's journey

- My orders: list the four sample orders.
- Track order 1040: Processing. Cancel order 1040, then Yes, then track it again: Cancelled.
- Track order 1041: Shipped.
- Refund 1042: asks before recording a simulated ₹3,200 refund. Ask “What is the returns policy?” and the same confirmation stays visible. Select Yes once, then ask again to see the duplicate-refund guard.
- Track order 1045: Shipped, with a sample overdue date.
- Track order 1004: denied. It is intentionally assigned to another demo account.
- Track orders 1041 and 1042: asks for one order, without creating a ticket.
- Talk to a human: writes a simulated support ticket. No human is contacted.
- New chat clears the conversation but keeps the sample order changes. Type “reset demo” to start over with the original sample orders. Each browser profile gets its own sample data, which is temporary.

## Tests

    uv run --python 3.12 --with langgraph==1.2.22 --with pydantic==2.14.3 --with pytest python -m pytest -q

The storefront uses per-visitor, in-memory SQLite by default. The private staff dashboard will not see this isolated demo activity. To test the original storefront-to-staff workflow on your laptop only, set RELAY_LOCAL_SHARED_DB=1 before starting the storefront (and start the dashboard separately, using the full dependencies in the README). That mode retains the original shared SQLite file and the original shopper fixture with order 1042; it must not be used for a public demo.

The storefront changes include configurable HOST, PORT and PUBLIC_ORIGIN. This version was tested locally, not deployed or checked on Render. Treat it as a synthetic-data portfolio demo, not a production support system.
