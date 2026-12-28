# Project instructions for Claude

## Do not run plugin evals

Do not run `claude plugin eval`, in any form, without the user's explicit approval in the current conversation. Every eval case is a billed model session plus judge calls. This applies even when a case looks cheap, and even when it runs on a temporary copy.

Before asking for approval, say which cases you want to run, how many runs, and roughly what it will cost. Wait for a clear yes. Approval for one run does not carry over to the next.

The same applies to any other command that makes billed model calls.
