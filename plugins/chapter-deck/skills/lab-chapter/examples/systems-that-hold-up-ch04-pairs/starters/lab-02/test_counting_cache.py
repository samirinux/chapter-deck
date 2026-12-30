import unittest

from counting_cache import CountingCache


def look_up(word):
    return f"the meaning of {word}"


class CountingCacheTests(unittest.TestCase):
    def ratio_after(self, *words):
        cache = CountingCache()
        for word in words:
            self.assertEqual(cache.get(word, look_up), f"the meaning of {word}")
        return cache.hit_ratio()

    def test_no_requests(self):
        self.assertEqual(self.ratio_after(), 0)

    def test_new_words_are_misses(self):
        self.assertEqual(self.ratio_after("sun", "moon"), 0)

    def test_the_same_word_again_is_a_hit(self):
        self.assertEqual(self.ratio_after("sun", "sun", "sun", "moon"), 0.5)


if __name__ == "__main__":
    unittest.main()
