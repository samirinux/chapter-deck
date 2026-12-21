"""A tiny shop that keeps product prices in a cache."""


class Shop:
    def __init__(self, prices):
        self.database = dict(prices)
        self.cache = {}

    def get_price(self, product):
        if product not in self.cache:
            self.cache[product] = self.database[product]
        return self.cache[product]

    def set_price(self, product, price):
        self.database[product] = price
        self.cache.pop(product, None)
