---
version: 1.0.0
changelog:
  - 1.0.0: initial description for the mocked, backend-free tool
---
Returns the account balance of the current user, one block per currency (USD, UAH, EUR): available amount, outstanding debt and, when present, a short statistics line (for example the number of delivered parcels).

Use it when the user asks how much money is on their account, whether they owe anything, or why a payment or delivery is blocked by debt. The tool takes no user id: the server has no authorization and always serves one fixed demo user, so never ask the user for an id or login.

Input: `language` (en, uk, ru, uz; default uk).

A negative debt value means the user has unpaid parcels; the response says so, and you should suggest checking the parcel list. If there is no balance data, the tool returns a "balance unavailable" message; report that plainly and do not make up amounts.
