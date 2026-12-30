# Two systems, two choices

**Case A: recipes.** A website has 200,000 recipes. Its editors change about 10 recipes a day. On most days, readers
open only 3,000 of them. If a reader sees a small correction a few minutes late, nobody minds.

**Case B: seats.** A theatre sells tickets online. The number of free seats changes with every sale, and almost every
visitor looks at it. If the page shows a seat that is already sold, a customer gets angry.

**Case A: my choice**

Cache-aside.

**Case A: my reason, and what it costs**

Only 3,000 of 200,000 recipes are read, so we should not fill the cache with the others. A correction can show a few minutes late, and the case says that nobody minds.

**Case B: my choice**

Write-through.

**Case B: my reason, and what it costs**

Almost every visitor reads the number of seats, so nothing is stored for nothing, and it must always be right. Each sale becomes a little slower, which is better than selling a seat twice.
