"""The page cache of a news site. Times are in seconds, and the caller says what time it is."""


class PageCache:
    def __init__(self, ttl, load):
        """Keep each page for `ttl` seconds. load(name) reads a page from the slow database."""
        self.ttl = ttl
        self.load = load
        self.entries = {}
        self.requests = 0
        self.hits = 0

    def get(self, name, now):
        """Return the text of a page, from the cache if it is there and less than `ttl` seconds old."""
        self.requests += 1
        if name in self.entries:
            text, loaded_at = self.entries[name]
            if now - loaded_at < self.ttl:
                self.hits += 1
                return text
        text = self.load(name)
        self.entries[name] = (text, now)
        return text

    def hit_ratio(self):
        """The share of requests that the cache answered, from 0 to 1. Before the first request it is 0."""
        return self.hits / self.requests if self.requests else 0
