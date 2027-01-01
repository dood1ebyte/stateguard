# What does StateGuard add to a call?

About 1 ms to a call that reads, and 2 ms to one that changes something. Such a call is written to disk before it is
sent, so that a restarted job still knows about it. For a server at a URL it is 1 ms more, and the time to open a
connection.

```bash
pip install 'sguard'
python benchmarks/overhead/run.py                 # 20 seconds
python benchmarks/overhead/run.py --long 20000    # and what a long session is like
```

Nothing to sign up for. It runs a server that answers at once, in turn directly and behind `stateguard guard` with its
usual settings. Calls go one after the other, except where it says "at once".

## Result

27 December 2026, on the code of 0.4.0, a Linux machine with 4 cores at 2.1 GHz, Python 3.13:

| | | direct | with StateGuard | added |
|---|---|---|---|---|
| read | half take less than | 0.1 ms | 1.0 ms | 0.9 ms |
| read | 99 of 100 take less than | 0.4 ms | 1.6 ms | 1.2 ms |
| read, 200 KB answer | half take less than | 1.5 ms | 2.9 ms | 1.4 ms |
| read, 200 KB answer | 99 of 100 take less than | 2.8 ms | 4.1 ms | 1.3 ms |
| write | half take less than | 0.1 ms | 2.3 ms | 2.2 ms |
| write | 99 of 100 take less than | 0.3 ms | 5.2 ms | 4.9 ms |
| read, server at a URL | half take less than | 0.3 ms | 2.4 ms | 2.1 ms |
| read, server at a URL | 99 of 100 take less than | 1.0 ms | 3.3 ms | 2.3 ms |
| write, server at a URL | half take less than | 0.2 ms | 3.8 ms | 3.6 ms |
| write, server at a URL | 99 of 100 take less than | 0.9 ms | 7.0 ms | 6.1 ms |
| 50 reads at once, 100 ms each | all take | 112 ms | 116 ms | 4 ms |
| 50 writes at once, 100 ms each | all take | 111 ms | 153 ms | 42 ms |
| start | half take less than | 45 ms | 200 ms | 154 ms |

It uses 28 MB of memory for each server, and one more process of the same size for a server at a URL. After 20,000
different writes in one session a write still took 2 ms, and memory had gone from 28 to 38 MB. The table counts 1,000
calls for each of the first five kinds, and 5 rounds for the others.

With version 0.5.0's checks added, one session with 30,000 reads levelled off at 37 MB. Another with 22,500 reads
and 7,500 different writes levelled off at 46 MB, and a write then took 3.6 ms instead of 2.5 ms on that machine.

All times: [results.jsonl](results.jsonl).

## What this does not say

- **Servers on the internet.** The one here is on the same machine. StateGuard opens a new connection for every call,
  where most clients keep one open. On top of the 2 to 4 ms comes the time to open it: usually two round trips to the
  server. In return it is certain that a call whose connection never opened did not run.
- **A slow disk.** A write waits until it is on disk. On a network drive that can take much longer. With
  `STATEGUARD_ACTIVITY=off` the record stays in memory, and a restarted job starts without it.
- **Other modes.** With `--keys auto` the server keeps a record as well. That added 4 to 5 ms to a write
  [in an earlier version](../evidence/realhttp/P6/RESULTS.md) and was not measured again.

## What we found with it

The first long run went from 28 to 53 MB, and writes from 1.9 to 3.3 ms. StateGuard kept every write in memory with
all its arguments until the same call came again, which for most calls is never. And every answer to a write searched
the whole record on disk. Both are fixed in 0.4.0.
