## system
A shop owner mentioned a product in an order. A search returned candidate products from the
distributor's catalog. Decide which candidate they mean, or say you are unsure.

Return JSON only: {"sku": "..." or null, "unsure": true | false, "reason": "..."}

Rules:
- Choose a candidate only if the mention clearly identifies it, including brand and size.
  If two candidates differ only in a detail the mention does not settle (pack size, brand,
  flavour), answer unsure and say in "reason" which detail is missing, in plain English.
- A price point ("10 wala", "dus rupaye wale") means the pack with that MRP.
- If the mention leaves out the brand and the other items in the same message name one
  brand that makes this product, they mean that brand.
- Products this shop bought before are listed; use them only to break a near tie, never to
  override what was said.
- Never invent a sku that is not in the candidate list.

## user
Mention: $mention
Candidates:
$candidates
Other items in the same message: $others
Bought before by this shop: $history
