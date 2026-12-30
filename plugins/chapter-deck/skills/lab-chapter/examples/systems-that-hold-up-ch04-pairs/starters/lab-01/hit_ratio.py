"""Count how many page requests a small cache can answer."""

requests = ["home", "cart", "home", "home", "cart"]

cache = set()
hits = 0
for page in requests:
    if page in cache:
        hits += 1
    else:
        cache.add(page)  # a miss: read the page from the database, and keep it

print(f"{hits} hits in {len(requests)} requests")
print(f"hit ratio: {hits / len(requests):.0%}")
