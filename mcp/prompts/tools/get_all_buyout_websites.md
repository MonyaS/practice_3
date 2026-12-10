---
version: 1.0.0
changelog:
  - 1.0.0: initial description for the mocked, backend-free tool
---
Returns the list of online shops the buyout (purchase-on-behalf) service works with, grouped by country (China, Korea, Japan) and sorted alphabetically, with the total number of shops.

Use it when the user asks which shops or marketplaces can be bought from, whether a specific shop is supported, or which countries are covered. Check the user's shop against the returned list and answer from it; do not name shops that are not in the list.

Input: `language` (en, uk, ru, uz; default uk) - the language the user writes in.

The response also says that if a shop is missing, the user can send a link to the product page and the buyout will still be arranged. Pass this on when the shop is not in the list. The tool takes no filters and always returns the full list; if the list is empty it returns an "unavailable" message.
