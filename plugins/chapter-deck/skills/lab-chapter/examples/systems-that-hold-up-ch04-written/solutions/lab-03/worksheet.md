# Plan a cache for a library website

The website of a city library shows a page for each book: the title, the writer, a short text, and how many copies are
free today. Librarians correct about 5 texts a week. The number of free copies changes all day. On Monday mornings, the
website gets ten times more visitors than usual, and its database is slow.

**Which data do you cache, and how does it get into the cache?**

The title, the writer and the text, with cache-aside, because many books are never opened. The number of free copies is written to the cache with each loan, because every visitor of a page reads it.

**How does old data leave the cache?**

A corrected text deletes its cached copy, and every entry also expires after one hour. The number of free copies expires after one minute, in case one update was missed.

**How will you know that the cache helps?**

We measure the hit ratio every day. If it is low, we ask which pages are read only once.

**What happens on a Monday morning if the cache is empty?**

Thousands of visitors would hit the slow database at once. Only one request loads each page while the others wait, and we load the 500 most popular books before the doors open.
