"""A cache for a dictionary app. It counts how often it could help."""


class CountingCache:
    def __init__(self):
        self.entries = {}
        self.requests = 0
        self.hits = 0

    def get(self, word, look_up):
        """Return the meaning of a word. Call look_up(word) only if it is not in the cache."""
        self.requests += 1
        if word in self.entries:
            self.hits += 1
        if word not in self.entries:
            self.entries[word] = look_up(word)
        return self.entries[word]

    def hit_ratio(self):
        """The share of requests that the cache answered, from 0 to 1. Before the first request it is 0."""
        if self.requests == 0:
            return 0
        return self.hits / self.requests
