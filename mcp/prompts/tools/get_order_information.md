---
version: 1.0.0
changelog:
  - 1.0.0: initial description for the mocked, backend-free tool
---
Looks up one order by its tracking number and returns its current status and details. The tracking number is searched in this order: parcel, product inside a parcel, product order at the warehouse, buyout order.

Use it when the user asks where their parcel, item or buyout order is, what its status is, or when it will arrive.

CRITICAL: `track_number` must be the ACTUAL number the user gave you. NEVER invent it, NEVER use placeholders or examples. If the user did not provide a number, do NOT call this tool: ask for it first. Supported formats: MGRMY..., MGCMY..., ORD-..., PC-..., numeric product IDs.

Inputs: `track_number` (required), `language` (en, uk, ru, uz; default uk).

What comes back depends on the match:
- Parcel: items inside, status, delivery price and type, calculated weight, paid or not, recipient, address, expected arrival date and the latest tracking event (date, status, country, city). Parcel numbers starting with "MC" are still being assembled: only the status is shown.
- Product order: description, category, price, weight and volumetric weight, brand flag, status and last status update. Weight 0 means the item has not reached the warehouse yet; the response then contains instructions for you (do not call this tool again, ask the user for an approximate weight if they need a calculation, and advise on items stuck in "expected" status). Follow those instructions.
- Buyout order: number, status, date, total value and the list of items with their statuses and cabinet track numbers.
- Nothing found: a "not found" message asking the user to check the number. Do not retry with a different number you made up.

Treat the returned data as the only source of truth about the order.
