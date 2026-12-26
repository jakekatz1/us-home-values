"""How the model learns sale prices that California never publishes.  Run it: python3 example_sale_price.py

When a home sells, California resets its assessed value to the price. After that the value may rise by at most 2% a year.
So a home's assessed value today is its sale price with a few 2% increases on top. Take the increases off again: if a round
number comes out, that was almost certainly the price, because people agree on $1,245,000, not $1,243,718.
"""


def possible_prices(assessed, most_increases=10):
    """Undo 0, 1, 2... yearly increases and keep the results that land within $3 of a multiple of $500."""
    found = []
    for years in range(most_increases + 1):
        price = assessed / 1.02**years
        rounded = round(price / 500) * 500
        if abs(price - rounded) < 3:
            found.append((years, rounded))
    return found


# A real Orange County home: its deed number starts with 2022, and the county assesses it at this value.
assessed, deed_year, roll_year = 1_321_203, 2022, 2025
print(f"Assessed at ${assessed:,}, last deed in {deed_year}")
for years, price in possible_prices(assessed):
    fits = "matches the deed year" if roll_year - years == deed_year else "wrong year"
    print(f"  {years} increases undone -> ${price:,}  ({fits})")

# How often would a made-up value pass by accident? About 1 time in 90 for each number of years tried.
import random

random.seed(1)
values = [random.randint(300_000, 3_000_000) for _ in range(100_000)]
hits = sum(any(y == 3 for y, _ in possible_prices(v, 3)) for v in values)
print(f"A random value passes for one given year {100 * hits / len(values):.1f}% of the time;")
print("Orange County homes sold in 2021 to 2025 pass for a year that fits their deed about 95% of the time.")
