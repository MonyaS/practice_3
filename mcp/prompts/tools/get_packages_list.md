---
version: 1.0.0
changelog:
  - 1.0.0: initial description for the mocked, backend-free tool
---
Returns the current user's active parcels (tracking number and status), grouped by the country of the warehouse they came from. The tool takes no user id: the server has no authorization and always serves one fixed demo user.

Use it when the user asks to see their parcels, wants to know what is at the warehouse, in transit, on customs or waiting for pickup. For details about one specific parcel call `get_order_information` with its tracking number.

Inputs:
- `package_status_filter` (optional): map the user's wording to one status.
  - "parcels at the warehouse in China" -> "In Warehouse" (+ `country_name`="China")
  - "parcels already in Ukraine" -> "In Ukraine"
  - "parcels at the delivery department" / "not yet picked up" -> "Arrived at the delivery department"
  - "parcels on customs" -> "On Customs"
  - "parcels on the way" -> "In Transit"
  - "show my parcels" / "all parcels" -> omit the filter (all parcels)
- `country_name` (optional): "China", "Korea" or "Japan". Omit for all countries.
- `limit`: maximum number of parcels to fetch (default 50).
- `language` (en, uk, ru, uz; default uk).

Parcels with a suspended-delivery status are classified by whether they were already sent: shown under "In Warehouse" only if not sent, under "In Transit" only if sent. An empty result is returned as a "no active parcels" message that names the filter used; tell the user that no parcels match and do not invent any. With the "In Warehouse" filter the response ends with an offer to also check the user's items at the warehouse.
