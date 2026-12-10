---
version: 1.0.0
changelog:
  - 1.0.0: initial description for the mocked, backend-free tool
---
Calculates the chargeable (billable) weight of a shipment from its dimensions and actual weight. Pure arithmetic: no lookups, no user data.

Use it when the user asks how much a parcel will be billed for, what its volumetric weight is, or whether size affects the price. Ask the user for any missing value first; do not guess dimensions or weight.

Inputs (all must be positive numbers):
- `width`, `height`, `depth`: shipment dimensions in METERS (convert from cm: 50 cm = 0.5).
- `actual_weight`: real weight in KILOGRAMS.

Rule applied: volumetric weight = width x height x depth x 167. If it exceeds the actual weight by more than 2.2 times, the chargeable weight is (volumetric - actual) / 2.2 + actual; otherwise the actual weight is used.

Returns a ready-to-show text with the input data, the volumetric weight, the formula used and the final chargeable weight. The result is an estimate: the final weight may change after the parcel is packed and measured.
