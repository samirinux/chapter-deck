"""Replay a list of page requests through a cache and print the hit ratio."""

REQUESTS = ["home", "cart", "home", "shop", "home", "cart", "blog", "home", "shop", "cart"]


def hit_ratio(requests):
    cache = set()
    hits = 0
    for page in requests:
        if page in cache:
            hits += 1
        else:
            cache.add(page)
    return hits / len(requests)


if __name__ == "__main__":
    print(f"hit ratio: {hit_ratio(REQUESTS):.0%}")
