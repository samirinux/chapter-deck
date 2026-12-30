import unittest

from weather_cache import WeatherCache


class WeatherCacheTests(unittest.TestCase):
    def setUp(self):
        self.loads = 0
        self.cache = WeatherCache(ttl=60)

    def load(self, city):
        self.loads += 1
        return f"{city}, report {self.loads}"

    def test_a_fresh_report_comes_from_the_cache(self):
        self.assertEqual(self.cache.get("Oslo", 0, self.load), "Oslo, report 1")
        self.assertEqual(self.cache.get("Oslo", 59, self.load), "Oslo, report 1")

    def test_an_old_report_is_loaded_again(self):
        self.cache.get("Oslo", 0, self.load)
        self.assertEqual(self.cache.get("Oslo", 60, self.load), "Oslo, report 2")

    def test_a_popular_city_gets_a_new_report_too(self):
        for now in (0, 25, 50):
            self.cache.get("Oslo", now, self.load)
        self.assertEqual(self.cache.get("Oslo", 75, self.load), "Oslo, report 2")


if __name__ == "__main__":
    unittest.main()
