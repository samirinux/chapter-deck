"""A cache with a fixed size. When it is full, it removes the least recently used entry."""


class LRUCache:
    def __init__(self, size):
        """Keep at most `size` entries."""
        raise NotImplementedError

    def get(self, key):
        """Return the value for `key`, or None if it is not in the cache. Reading an entry counts as using it."""
        raise NotImplementedError

    def put(self, key, value):
        """Store a value. If the cache is full, first remove the entry that was used least recently."""
        raise NotImplementedError
