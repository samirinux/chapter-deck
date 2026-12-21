import unittest

from lru_cache import LRUCache


class LRUCacheTests(unittest.TestCase):
    def test_a_stored_value_can_be_read(self):
        cache = LRUCache(2)
        cache.put("a", 1)
        self.assertEqual(cache.get("a"), 1)

    def test_a_missing_key_gives_none(self):
        self.assertIsNone(LRUCache(2).get("a"))

    def test_the_entry_unused_for_longest_is_removed_when_full(self):
        cache = LRUCache(2)
        cache.put("a", 1)
        cache.put("b", 2)
        cache.put("c", 3)
        self.assertIsNone(cache.get("a"))
        self.assertEqual(cache.get("b"), 2)
        self.assertEqual(cache.get("c"), 3)

    def test_reading_an_entry_keeps_it(self):
        cache = LRUCache(2)
        cache.put("a", 1)
        cache.put("b", 2)
        cache.get("a")
        cache.put("c", 3)
        self.assertIsNone(cache.get("b"))
        self.assertEqual(cache.get("a"), 1)

    def test_writing_an_existing_key_updates_it_and_keeps_it(self):
        cache = LRUCache(2)
        cache.put("a", 1)
        cache.put("b", 2)
        cache.put("a", 10)
        cache.put("c", 3)
        self.assertEqual(cache.get("a"), 10)
        self.assertIsNone(cache.get("b"))

    def test_the_cache_never_holds_more_than_its_size(self):
        cache = LRUCache(3)
        for n in range(10):
            cache.put(n, n)
        self.assertEqual([cache.get(n) for n in range(10)], [None] * 7 + [7, 8, 9])


if __name__ == "__main__":
    unittest.main()
