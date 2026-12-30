import unittest

from page_cache import PageCache


class PageCacheTests(unittest.TestCase):
    def setUp(self):
        self.loaded = []
        self.cache = PageCache(ttl=60, load=self.load)

    def load(self, name):
        self.loaded.append(name)
        return f"{name}, version {len(self.loaded)}"

    def test_a_new_page_is_loaded(self):
        self.assertEqual(self.cache.get("sport", 0), "sport, version 1")

    def test_a_page_is_loaded_only_once_while_it_is_fresh(self):
        for now in (0, 30, 59):
            self.assertEqual(self.cache.get("sport", now), "sport, version 1")
        self.assertEqual(self.loaded, ["sport"])

    def test_an_old_page_is_loaded_again(self):
        self.cache.get("sport", 0)
        self.assertEqual(self.cache.get("sport", 60), "sport, version 2")

    def test_each_page_has_its_own_age(self):
        self.cache.get("sport", 0)
        self.cache.get("music", 50)
        self.cache.get("sport", 70)
        self.cache.get("music", 70)
        self.assertEqual(self.loaded, ["sport", "music", "sport"])

    def test_the_hit_ratio_counts_an_old_page_as_a_miss(self):
        self.assertEqual(self.cache.hit_ratio(), 0)
        for now in (0, 10, 20, 100):
            self.cache.get("sport", now)
        self.assertEqual(self.cache.hit_ratio(), 0.5)


if __name__ == "__main__":
    unittest.main()
