# Systems That Hold Up — Chapter 4: Caching

*A sample chapter written for this plugin's examples. It is not taken from a published book.*

## Why remember anything?

Every time a web page loads, your application probably asks a database the same questions it asked a second ago. Most of those answers have not changed. A cache is simply a place where you keep recent answers so you can look them up quickly instead of asking again. Reading from memory takes microseconds; a round trip to the database can take milliseconds. That gap is the whole reason caching exists, and for read-heavy systems it is usually the low-hanging fruit of performance work.

A useful rule of thumb: if the same data is read ten times for every one time it is written, it is a candidate for caching.

## Hits, misses and the hit ratio

When the answer is already in the cache, we call it a *cache hit*. When it is not, it is a *cache miss*, and the application has to fall back on the slower source — usually the database — and then store the result for next time. The share of requests answered by the cache is the *hit ratio*. A cache with a hit ratio of 95% means only one request in twenty reaches the database.

Do not judge a cache by its size. Judge it by its hit ratio. A huge cache full of data nobody asks for is just an expensive way to waste memory.

## Patterns for filling the cache

The most common pattern is *cache-aside* (also called lazy loading). The application checks the cache first; on a miss it reads from the database and writes the answer into the cache. It is easy to set up and it only stores data that someone actually asked for.

In *write-through* caching, every write goes to the cache and the database at the same time. Reads are always fresh, but writes become slower, and you may fill the cache with data that is never read.

Neither pattern is a silver bullet. Pick the one that matches how your data is used.

## Keeping data fresh: expiry and invalidation

Here is the elephant in the room: a cache can lie. If the price of a product changes in the database but the old price is still in the cache, customers see the wrong number. The cached copy has become *stale*.

There are two main tools against stale data. The first is a *time-to-live* (TTL): each entry is thrown away automatically after a fixed time, such as sixty seconds. The second is *invalidation*: when the data changes, the code that changed it also deletes the cached copy. Invalidation is precise but easy to get wrong, because every place that writes the data has to remember to do it. As the old joke goes, there are only two hard things in computer science, and cache invalidation is one of them.

Teams under pressure often cut corners here, setting a very long TTL and hoping for the best. It works until it doesn't.

## When the cache is full: eviction

Memory is limited, so sooner or later the cache will run out of space. Something has to go. The rule that decides what to remove is the *eviction policy*. The most popular policy is *LRU* — least recently used — which throws away the entry that has gone unused for the longest time. It is a good default because data that was useful recently tends to be useful again.

## The thundering herd

Caches can also fail in dramatic ways. Imagine a very popular entry expires. In the same instant, thousands of requests miss the cache, and all of them hit the database at once. Requests pile up, the database slows down, and the slowdown makes even more requests miss. This is called a *thundering herd* or *cache stampede*.

The fix is to make sure only one request rebuilds the missing entry while the others wait, or to refresh popular entries shortly before they expire. Adding a little random variation to each TTL also helps, so that entries do not all expire at the same moment.

## Summary

Caching is a double-edged sword. Done well, it makes a slow system feel instant and protects the database from load. Done carelessly, it serves stale data and can bring a system down when it fails. Measure the hit ratio, choose an expiry strategy on purpose, and plan for the moment the cache is empty.
