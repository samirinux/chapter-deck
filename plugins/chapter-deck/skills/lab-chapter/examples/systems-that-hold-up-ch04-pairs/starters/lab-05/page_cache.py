"""The page cache of a news site. Times are in seconds, and the caller says what time it is."""


class PageCache:
    def __init__(self, ttl, load):
        """Keep each page for `ttl` seconds. load(name) reads a page from the slow database."""

    def get(self, name, now):
        """Return the text of a page, from the cache if it is there and less than `ttl` seconds old."""

    def hit_ratio(self):
        """The share of requests that the cache answered, from 0 to 1. Before the first request it is 0."""
