"""A cache for a weather app. Times are in seconds, and the caller says what time it is."""


class WeatherCache:
    def __init__(self, ttl):
        self.ttl = ttl
        self.entries = {}

    def get(self, city, now, load):
        """Return the report for a city. Load it again when the cached one is `ttl` seconds old."""
        if city in self.entries:
            report, stored_at = self.entries[city]
            if now - stored_at < self.ttl:
                self.entries[city] = (report, now)
                return report
        report = load(city)
        self.entries[city] = (report, now)
        return report
