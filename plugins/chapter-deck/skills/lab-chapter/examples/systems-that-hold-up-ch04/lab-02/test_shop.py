import unittest

from shop import Shop


class ShopTests(unittest.TestCase):
    def test_a_price_is_read_from_the_database(self):
        self.assertEqual(Shop({"tea": 3}).get_price("tea"), 3)

    def test_a_price_that_did_not_change_still_comes_from_the_cache(self):
        shop = Shop({"tea": 3})
        shop.get_price("tea")
        shop.database["tea"] = 99  # changed behind the shop's back, so only a cache can still say 3
        self.assertEqual(shop.get_price("tea"), 3)

    def test_a_changed_price_is_seen_at_once(self):
        shop = Shop({"tea": 3})
        shop.get_price("tea")
        shop.set_price("tea", 4)
        self.assertEqual(shop.get_price("tea"), 4)

    def test_other_products_stay_cached_when_one_price_changes(self):
        shop = Shop({"tea": 3, "jam": 5})
        shop.get_price("tea")
        shop.get_price("jam")
        shop.set_price("tea", 4)
        shop.database["jam"] = 99
        self.assertEqual(shop.get_price("jam"), 5)


if __name__ == "__main__":
    unittest.main()
