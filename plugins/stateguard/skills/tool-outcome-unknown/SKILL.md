---
name: tool-outcome-unknown
description: 'What to do when a tool call may or may not have run. Use when an MCP tool answers "Outcome unknown" or "Not sent: an identical call" or "Not sent: this call does the same as an earlier one", or when a call that pays, refunds, books, sends, creates or deletes something timed out, was cancelled, lost its connection or failed with "socket hang up", 502 or 504. Use it before you make such a call again.'
license: Apache-2.0
---

# The answer got lost. Did the call run?

A lost answer is not a failed call. The refund may have been made and only the reply dropped. Making
the call again is a guess with someone's money, inbox or data.

0. **Does the message say "You can send exactly the same call again, with the same ..."?** Then do
   that, with nothing changed. This tool does one id only once.
1. **Do not repeat it yet.** Not with the same arguments, and above all not with changed ones: a new
   reference number, a reworded message or a slightly different amount makes it a new action that no
   service can recognise as a repeat.
2. **Look.** If the message names a tool ("To find out whether it ran, use ..."), use that one.
   Otherwise use a tool that only reads, and search by what you already know: the order and its
   refunds, your own reference number, the recipient and the time, the title. If an answer says that
   the call went out under another number ("sent with that call's ..."), search for that number.
3. **Found it?** Then it is done. Go on with what you found, and give the user its id.
4. **Not there?** That is not proof yet, because some services take a while to show it. Look again
   after half a minute. If it is still missing, and the place you looked in would show it, make the
   call once more with exactly the same arguments, the same key or reference number included.
5. **Cannot tell?** Stop, and ask the user. Say what you called, with which arguments and when, that
   it may or may not have happened, and where they can check. Do not report it as done or as failed.

"Not sent: an identical call ..." comes from StateGuard. That second request did not run; the first
one may have. StateGuard lets an identical call through again once the time in its message is over,
or, where the message says so, once you have looked. Do steps 2 to 4, not a way around it.

"Not sent: this call to ... does the same as an earlier one ..." means that the two differ only in the
fields it names, such as a request id. A new id does not make it a new action. If the user does want it
done twice, wait until the message says that it can go, and send it then.

"In another session or before a restart" means that you are probably the second run of the same job,
and the first run got this far. Find out what it already did, and go on from there. If you cannot look,
because you lack an order number for example, say so to the user and stop. Do not wait out the time.

**"StateGuard: ... did run, and what follows is its answer"** is no lost answer. The call ran, and the
rest of the message is what it said. Use that. Do not make the call again.

An error is not always a no. "socket hang up", "timeout exceeded", "502", "504" or "no response" from
a tool that changes something mean that the reply was lost, not that nothing happened. The same goes for
an error that gives no reason, such as "internal server error" or "Error executing tool". Look first.
