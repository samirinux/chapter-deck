"""A shop that caches one price. The time is a number, so the result is always the same."""

TTL = 60  # seconds

price_in_database = 10
cache = {}


def read_price(now):
    if "price" in cache:
        price, stored_at = cache["price"]
        if now - stored_at < TTL:
            return price, "cache"
    cache["price"] = (price_in_database, now)
    return price_in_database, "database"


for now in (0, 30, 59, 90):
    if now == 30:
        price_in_database = 12  # the shop changes the price
    price, source = read_price(now)
    print(f"second {now}: {price} from the {source}")
