# Systems That Hold Up — Chapter 6: Work That Waits

*A chapter written for these tests. It is not taken from a published book.*

A small company sells concert tickets. On an ordinary day, a few hundred people buy a ticket, and each purchase makes the application do several things: take the payment, write the order, draw a PDF ticket, send an email, and tell the accounting system. The buyer waits while all of this happens. One Friday, a famous band announces a show, and ten thousand people arrive in the same quarter of an hour. The email provider slows down. Because every purchase waits for its email, every purchase slows down too. Buyers press the button again. Within minutes the whole shop is stuck, and the payment system, which was healthy, gets blamed first.

This chapter is about the tool that could have saved that Friday, and about the many ways in which the same tool can cause a different disaster.

## Accept now, do later

A *queue* is a list of tasks that are waiting to be done. One part of the system, the *producer*, adds a task to the list. Another part, the *consumer* or *worker*, takes tasks from the list and does them. The two parts never call each other directly.

The first gain is that the person who asks no longer waits for the whole job. The ticket shop takes the payment and writes the order while the buyer watches, because the buyer needs to know whether they have a seat. It puts "send the email" and "tell accounting" on a queue, and answers at once. If the email provider is slow, or even down for an hour, people can still buy tickets. The emails leave later.

The second gain is that each side can change alone. The team can restart the workers, add more of them, or replace the email code, and the shop keeps selling. In the words of the trade, the two sides are *decoupled*: a problem on one side does not immediately become a problem on the other.

The question to ask about each step is simple: does the user need the result before we can answer? If yes, do the step now. If no, it is a candidate for the queue.

## Do not lose the task on the way in

The shop now writes the order to its database and then adds "send the ticket" to the queue. These are two separate steps, and the program can stop between them. If it stops after the first step, the order exists but no ticket will ever be sent. Nobody gets an error. The buyer has paid, the order looks normal, and the first sign of trouble is a person at the door of the concert without a ticket.

Doing the steps in the other order does not help. If the task is added first and the order is then refused by the database, a worker sends a ticket for an order that does not exist. A database and a queue are two different systems, and an ordinary transaction cannot cover both.

A common answer is the *outbox*. In the same database transaction that saves the order, the application writes a second row into a table of tasks that must be sent. Either both rows are saved or neither is. A small separate program reads that table, adds each task to the queue, and marks the row as sent. If it stops halfway, it starts again from the rows that are not yet marked. It may add the same task twice, which is a problem that a consumer must be able to handle in any case, but it cannot forget one.

The general lesson is to find every point where one system hands work to another, and to ask what happens if the program dies exactly there.

## A queue absorbs a burst, not a flood

It is tempting to think of a queue as extra capacity. It is not. A queue does no work. It only holds work until a worker is free.

Suppose the workers can send 100 emails per second. On Friday, orders arrive at 300 per second for five minutes. During those five minutes the queue grows by 200 messages each second, so it reaches 60,000 messages. When the rush ends and orders fall to 20 per second, the workers have 80 spare sends each second, and they clear the backlog in about twelve minutes. Every buyer gets an email, some of them late. This is a queue doing its job: it turned a sharp peak into a long, low hill.

Now suppose that orders stay at 120 per second, day after day, while the workers still send 100. The queue grows by 20 messages every second and never shrinks. No size of queue fixes this. It only decides how long it takes before something breaks.

So the first thing to compare is the *arrival rate*, how fast work comes in, with the *service rate*, how fast it can be done. A burst is a short time when arrivals are faster. A flood is when they stay faster. A queue helps with the first and only postpones the second.

## Keep room to spare

A team that sees workers idle for much of the day often wants to remove some. Surely a system that is busy 95% of the time is better value than one that is busy 60% of the time. The waiting line tells a different story.

The share of time that workers are busy is called *utilisation*. When utilisation is low, a new task almost always finds a free worker and starts at once. As utilisation rises, more tasks arrive while everyone is busy, and they have to wait. The waiting time does not rise in a straight line. In a simple model with one worker and tasks that arrive at random, the average wait at 50% utilisation is as long as one task. At 80% it is four tasks long. At 90% it is nine, and at 95% it is nineteen. The last few percent are by far the most expensive.

The reason is that arrivals are uneven. Tasks do not come one by one at polite intervals; they come in clumps. A worker with spare time can recover from a clump before the next one arrives. A worker with no spare time cannot.

Idle capacity is therefore not only waste. It is what lets the system recover. Many teams aim to keep their workers below 70% or 80% busy at the normal daily peak, and they treat a higher number as a warning, not as a success.

## Little's law

One small formula connects the things that a team can measure. It is called *Little's law*, and it says that the average number of tasks in a system equals the average arrival rate multiplied by the average time that each task spends there.

If 50 orders arrive per second, and each spends 2 seconds between arriving and being finished, then on average 100 orders are inside the system at any moment. The law works in every direction. If you know that the queue holds 6,000 messages and that 100 arrive per second, then a message spends about 60 seconds in the system, without timing a single one.

The law is useful because it needs very few assumptions. It does not care how the work is scheduled or how uneven the arrivals are, as long as the system is stable, which means that it is not growing without limit. It gives a quick check on any plan. A team that wants each task finished within 5 seconds, with 200 arrivals per second, must be able to hold no more than 1,000 tasks at once. If the design needs more, either tasks must finish faster or fewer of them must be let in.

## Give every queue a limit

Many queues are created with no maximum length, because a limit seems to create errors that would not otherwise happen. In fact the errors are already on their way. A queue without a limit only hides them.

Imagine that the workers stop on Friday evening and nobody notices. The unlimited queue accepts every message and reports success to every producer. By Monday it holds millions of messages, its memory or disk is full, and the machine that runs it fails. Now the problem is not late email. The shop cannot accept orders, because it cannot even write to the queue.

A *bounded* queue has a maximum. When it is full, adding a task fails, and the producer learns about the problem at the moment it happens, while there is still something to choose. It can try later, store the task somewhere else, or tell the user. A good way to choose the maximum is to ask how long a task may wait and still be useful. If the workers handle 100 per second and an email that is 10 minutes late is acceptable, a limit near 60,000 messages makes sense. A queue ten times longer would only hold work that nobody wants any more.

## Backpressure: ask the sender to slow down

When a queue is full, or nearly full, the best response is often to push the problem back to where the work comes from. This is called *backpressure*. The system that cannot keep up signals to the system in front of it that it must send less, and that system passes the signal on, as far as the source if necessary.

A blocked call is the simplest form: the producer tries to add a task, and the call does not return until there is room. A web service can answer "too many requests, try again in 30 seconds". A worker can ask for only as many messages as it can handle, and take no more until it finishes some of them. In each case, the slow part sets the pace.

Backpressure only helps if the sender can act on it. A nightly job that copies records can simply wait. A person who is buying a ticket can be shown a waiting room with their place in line. A sensor that produces a reading every second cannot slow down; for such a source, the only choices are to store the readings or to lose some of them.

## Shed load on purpose

Sometimes the work cannot be slowed and cannot all be done. Then the system must refuse some of it. Refusing work on purpose is called *load shedding*. It sounds like failure, but the alternative is usually worse: if a system accepts everything, it serves everything slowly, and then most requests time out before they are finished. The machines work hard and produce nothing that anyone receives.

Good load shedding is a decision made in advance. First, decide what matters most. The ticket shop can drop "recommend similar concerts" without anyone noticing, can delay the accounting update for hours, and must not lose a payment. Second, refuse early, before any work has been done. A request that is rejected at the door costs almost nothing, while one that is abandoned halfway has used resources that another request needed. Third, say clearly that the request was refused, so that the sender does not believe that it succeeded.

## Watch the age, not only the length

Teams often put an alarm on the length of a queue: warn me above 10,000 messages. Length alone says little. A queue of 10,000 messages that are cleared in two seconds is healthy. A queue of 50 messages that have not moved since this morning is a serious problem, because it means that no worker is taking them.

The better measure is the *age of the oldest message*: how long the task that has waited longest has been waiting. It speaks the language of the user. "The oldest email has waited 40 minutes" says directly what a buyer is experiencing. It also catches the quiet failures, such as one stuck worker or one forgotten partition, that a length alarm misses.

Set the alarm from the promise that you made. If users expect their ticket within 5 minutes, an alarm when the oldest message is 2 minutes old leaves time to act before the promise is broken.

## Messages arrive more than once

A worker takes a message, sends the email, and then loses power before it can report that the work is done. What should the queue do? It cannot know whether the email was sent. It can delete the message when it hands it out, and risk losing work, or it can keep the message until the worker confirms, and risk doing the work twice.

The confirmation is called an *acknowledgement*. Most queues keep a message until it is acknowledged. While a worker holds a message, the queue hides it from the other workers for a set time, often called a *visibility timeout* or *lease*. If the acknowledgement does not arrive in that time, the queue assumes that the worker has died and gives the message to another one. This promise is called *at-least-once delivery*: no message is lost, but some are delivered twice.

The timeout needs care. If it is shorter than the time that a slow task takes, a second worker starts the same task while the first one is still busy. If it is very long, the task of a dead worker waits a long time before anyone picks it up. Set it a little above the longest normal run, or let the worker extend it while it is still working.

## Make repeating safe

Because a message can arrive twice, the only safe plan is to make sure that doing a task twice has the same effect as doing it once. An operation with this property is called *idempotent*. Setting a seat to "sold" is idempotent: doing it again changes nothing. Adding 40 euros to a balance is not: doing it again takes money that the buyer does not owe.

Many operations can be made idempotent with an *idempotency key*, a unique name for one piece of work, such as the order number joined with the word "receipt". Before the worker acts, it records the key in a database that refuses a second copy of the same key. If the record already exists, the work was done, and the worker simply acknowledges the message. The record and the change should be saved in one transaction, so that a crash cannot leave one without the other.

Some effects, such as an email sent by another company, cannot be saved in your transaction. There a small risk of a duplicate remains. Some providers accept an idempotency key themselves; use it when they do.

## Retry with patience

Many failures are temporary: a network drops a packet, a database is restarting. Trying again usually works. The danger lies in how you try again.

If a thousand workers fail at the same moment and each retries immediately, the service that was struggling receives a thousand new requests at once, then a thousand more. The retries keep it down. The standard remedy is *exponential backoff*: wait 1 second before the first retry, then 2, then 4, then 8, up to a maximum. This gives the service longer and longer periods in which to recover.

Backoff alone is not enough, because workers that failed together will also retry together. Add *jitter*, a random amount of time, to each wait, so that the retries spread out. And do not retry errors that cannot succeed. A request with a badly formed email address will be just as bad in an hour.

## Retries multiply

Retries have a second danger that is harder to see. Suppose that the web server calls the order service, which calls the payment service, which calls the bank, and that each of the three callers makes up to 3 attempts. When the bank fails, one click by a buyer can become 3 times 3 times 3, or 27, calls to the bank. The layer that is already broken receives the most traffic exactly when it can handle the least.

Two rules help. First, retry in one layer only, usually the one closest to the failing call or the one that knows whether repeating is safe, and let the other layers pass the error up. Second, give retries a *budget*: for example, allow retries to add no more than 10% to the normal number of requests. When the budget is used up, fail at once. A budget turns a possible storm into a small, fixed cost.

## Set aside the messages that cannot succeed

Some messages fail every time. An order may refer to a customer who was deleted, or contain a character that crashes the code that draws the ticket. Such a message is called a *poison message*. If the queue keeps giving it back, a worker crashes, restarts, takes it again and crashes again. If messages are processed strictly in order, everything behind it stops.

The usual answer is a *dead-letter queue*. After a fixed number of failed attempts, often 5, the message is moved to a separate queue and the workers carry on with the rest. The dead-letter queue is not a rubbish bin. Someone must receive an alarm, look at what arrived, fix the cause, and then either send the messages through again or delete them deliberately. A dead-letter queue that nobody reads is only a slower way of losing data.

## Order is expensive

People often expect a queue to deliver messages in the order in which they were added. With one producer and one worker, that is easy. With many workers it is not: the second message may be finished before the first, and a retried message arrives after newer ones.

Keeping one strict order for everything means that only one worker can act at a time, so adding machines does not help. Usually strict order is not needed for everything. The updates for one order must be applied in sequence, but the updates for two different orders can happen in any order. So the queue is split by a *key*, such as the order number: all messages with the same key go to the same *partition*, which one worker reads in sequence, and different partitions are processed side by side. Where even that is not possible, give each update a version number, and let the worker ignore an update that is older than what it has already saved.

## Keep slow work away from fast work

The ticket shop uses one queue for everything. Then marketing sends a newsletter to 500,000 people. The receipts of buyers who paid a minute ago are now behind half a million newsletters.

The remedy is to give different kinds of work their own queues and their own workers. Receipts go on one, newsletters on another, and large reports on a third. A flood in one cannot delay the others. This is the same idea as the walls inside a ship that stop one leak from sinking it, and engineers call it a *bulkhead*. A single queue with priorities can also move urgent work forward, but be careful: if urgent work never stops arriving, the low priority work waits for ever. Separate workers guarantee that each kind of work makes some progress.

## Follow one task from end to end

With direct calls, a failure is easy to follow: the error appears in front of the person who asked. With a queue, the request and the work are separated by time and by machines. A buyer writes to say that no ticket came. The web server's log says that the order was accepted. Which worker took the task, when, and what happened to it?

The answer must be prepared before the question is asked. Give every task a unique identifier when it is first created, often called a *correlation ID*, and keep it with the message wherever the message goes: into the queue, into each retry and into the dead-letter queue. Every log line that concerns the task includes it. One search then shows the whole story of one order, in sequence.

Record a few facts for each task as well: when it was added, when a worker first took it, how many attempts were needed, and how it ended. The time between the first two facts is the waiting time, and the time after that is the working time. They have different cures. A long waiting time calls for more workers or less work. A long working time calls for faster code or a faster service behind it. A single total hides which of the two is wrong.

## After the outage: what to do with a backlog

The workers are repaired after two hours. The queue holds 700,000 messages. The natural wish is to process all of them, oldest first, as fast as possible. Both halves of that wish deserve a second look.

Some of the work has lost its value. A message saying "your login code is 4821" is useless two hours later, and sending it only confuses people. Give such messages an expiry time, and let the workers drop them without doing the work. Other work may be more valuable when it is new: a buyer who ordered a minute ago is still looking at the screen, while one who ordered two hours ago has already given up waiting. In that case, serve the newest messages first for a while, and work through the old ones with the capacity that is left.

Speed needs care too. Workers that drain a backlog at full power can overload the database that they write to, and cause a second outage right after the first. Raise the rate in steps and watch the systems downstream. Before an incident, work out how long a drain would take: the backlog divided by the spare capacity. With 700,000 messages and 80 spare sends per second, the answer is nearly two and a half hours, which is far better to know in advance.

## When not to use a queue

A queue is another system that can fail, that must be watched, and that someone must understand at three in the morning. It also changes what the user is told. "Your payment succeeded" becomes "your payment has been received and will be processed", and the application now needs a way to report a failure that happens later.

Do not add a queue when the user needs the answer before continuing, such as whether a password is correct. Do not add one to hide a service that is simply too slow for its normal load; it will only fill up. And do not add one where a direct call with a sensible timeout does the job. A queue earns its place when work can truly happen later, when the load comes in bursts, or when the two sides must be able to fail separately.

## Summary

A queue lets a system accept work now and do it later, and it smooths short bursts. Make sure that no task is lost on the way in, and that you can follow each one to its end. It does not add capacity, so keep spare room, give every queue a limit, and decide in advance how to slow the sender or refuse work. Watch how long the oldest message has waited. Expect every message to arrive twice, retry with patience and within a budget, and set aside the messages that cannot succeed. Finally, ask whether you need the queue at all.
