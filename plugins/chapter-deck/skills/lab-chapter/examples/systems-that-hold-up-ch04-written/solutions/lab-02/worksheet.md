# What is wrong with this plan?

A shop caches its prices. The team writes this plan:

> "Prices stay in the cache until they change, so we don't need a time limit. When an editor changes a price on the
> admin page, the admin page deletes the cached copy. Every night, a program from our supplier writes about 500 new
> prices to the database. So our customers always see the right price."

**The mistake**

The supplier's program also changes prices, but nothing deletes the cached copies of those prices.

**Who sees its effect, and for how long**

Customers see up to 500 old prices, and with no time limit they can see them for days.

**My new rule**

Every program that writes a price deletes its cached copy, and each entry also has a time-to-live of a few minutes, so a forgotten step can't last long.
