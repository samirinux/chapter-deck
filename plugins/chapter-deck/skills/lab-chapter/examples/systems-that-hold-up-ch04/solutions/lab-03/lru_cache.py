"""A cache with a fixed size. When it is full, it removes the least recently used entry."""

from collections import OrderedDict


class LRUCache:
    def __init__(self, size):
        """Keep at most `size` entries."""
        self.size = size
        self.entries = OrderedDict()

    def get(self, key):
        """Return the value for `key`, or None if it is not in the cache. Reading an entry counts as using it."""
        if key not in self.entries:
            return None
        self.entries.move_to_end(key)
        return self.entries[key]

    def put(self, key, value):
        """Store a value. If the cache is full, first remove the entry that was used least recently."""
        self.entries[key] = value
        self.entries.move_to_end(key)
        if len(self.entries) > self.size:
            self.entries.popitem(last=False)
