# Data

Generated with `python scripts/make_mock_data.py --today 2026-12-09` (seed 7). All brands,
shops and people are fictional. Re-run with today's date before a demo so the scheme dates
are current; the tests use the committed files and the fixed date.

| File | Rows | Notes |
| --- | --- | --- |
| `products.csv` | 156 | `aliases` is pipe-separated; `strip_qty` only for sachet strips |
| `retailers.csv` | 30 | R-001 to R-005 sit near their credit limit; fill `telegram_user_id` or use `/register` |
| `stock.csv` | 156 | 12 products low or out of stock |
| `schemes.csv` | 6 | `params` is JSON; `tiers` is pipe-separated; SCH-05 is expired on purpose |
| `orders.csv`, `order_lines.csv` | 240 / 1,543 | 8 weeks of history for "same as last time" |
| `units.csv` | 7 | spoken unit to canonical unit |
| `circulars/*.pdf` | 3 | scheme and policy text for question answering |

**Before recording voice notes:** the seed aliases come from patterns (size words, price
points, packet colours) in Hinglish Latin script. Have Hindi and Gujarati speakers edit them
and add the Gujarati forms they actually say; `make test` checks only the headers, so edit
freely.
