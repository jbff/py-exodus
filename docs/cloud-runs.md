# Long runs on a rented server

Full test suites and big batches of games can run on a rented server of 64 cores instead of your
own computer. The runner is a separate program, not part of this repository. Its own guide has the
rules on money and on who may start a server; read it first. This page has only what is particular
to py-exodus, whose settings are in [scripts/cloud.toml](../scripts/cloud.toml).

`CLOUDRUN` in your environment names the runner's `cloud.sh`, and `CLOUDRUN_RUNS` the folder where
it keeps its runs. From the top of your checkout:

```bash
CLOUD=$CLOUDRUN
T=$PWD/scripts/cloud.toml
$CLOUD up       # is a server up?
$CLOUD costs    # what has been spent
```

Use `guest` when a server is up: it costs nothing more. When none is (exit code 69), run short
things here, and use `run` in its place only for slow, full or heavy work. Run from the checkout
to be tested, or name it with `--src DIR`; it has to be a git checkout or clone, committed or not.

## The full suite

```bash
$CLOUD $T guest --minutes 12 --why "full suite of COMMIT" -- uv run --no-sync python -m pytest -q -n auto -p no:cacheprovider -rs
```

The exit code is pytest's own; 75, 70 and 69 mean there is no result. It takes 3 to 4 minutes on
32 cores, setup included. Two tests are skipped there, as they are in any plain clone.

## A batch of games

```bash
$CLOUD $T guest --minutes 15 --why "..." -- uv run --no-sync python scripts/ap2_batch.py play --seeds 0-31 --workers 32 --out traces/NAME
```

- `--out` must be under `traces/`: only that folder is brought back, to
  `$CLOUDRUN_RUNS/RUN/results/traces/NAME`. The last lines of the run name RUN.
- `--workers`: 64, or 32 on the smaller server (`up` tells which it is).
- A Walkthrough game takes about 2 to 2.5 minutes there and a Discovery game 5 to 7, with a core
  each. Ask for the minutes it needs and some to spare; the command gets 2 minutes less than
  `--minutes`.
- A snapshot made with `git archive` is not a git checkout: run `git init -q && git add -A` in it.

## Are they the same games?

Yes, key for key: checked on 2026-12-25 with `ap2_batch.py same`, Python 3.15.2 there and 3.15.3
at home. So games played there and here can be compared. Check again after a change of the Python
version or of the libraries:

```bash
python scripts/ap2_batch.py same traces/HERE $CLOUDRUN_RUNS/RUN/results/traces/NAME
```

Compare turns, never seconds: the server's cores are about twice as fast as those of the
computer they were compared with.

## Joining a server, and the time a run must fit in

- `guest` finds the server by itself, the one with the most time left. The server must stay up for
  the `--minutes` asked and 2 more, or nothing is run (exit code 69). `up` shows the time left.
- `--minutes` covers the setup (under a minute) as well as the command, and the run is stopped
  when it is over. For a batch: the rounds (games / workers, rounded up) times the longest game,
  and half as much again, since a guest may be slowed by others.
- **A guest ends when the main run ends,** even if its own minutes are not over: exit code 75, its
  finished files come back, and `CUT-OFF` says why. After that the server takes no new guests, and
  `up` says so.
- **`guest --keep-up --minutes N` is the exception:** it goes on for at most N minutes, the server
  stays up for it, and the time it adds is counted for py-exodus in `costs`. Only for work that
  would be worth a server of its own; agree on it first, as for starting one.
- With `run`, the longest is 180 minutes. The worst case is counted against the
  month until the server is gone.
- Start long runs in the background, with the output in a file, and keep that program alive: when
  it is stopped, the run is over.

## No result (exit code 75)

Neither a pass nor a failure. The last lines say why:

- A guest whose main run ended (below): send the seeds that are missing again.
- Out of time: send it again with more minutes or fewer games.
- Taken back by the provider, or no server free: send it once more, later; meanwhile short things here.
- Out of memory: a guest may use 30% of the server's. Look into it before trying again.
- The month's limit, or the brake: stop, and tell J. B. Never try to get round it.

The games that had ended are not lost: the runner copies the results back every minute while the
command runs, and the file `CUT-OFF` in the run's folder says why it was cut off and up to when.
A game's file is whole when its last line is its `end`; `ap2_batch.py` and `ap2_measures.py` tell
that by themselves and leave the others out. Batches are not sent to the server, so send only the
seeds that are missing. Then put their files into the same folder.

69 means that no server was up for long enough; 70 that the setup failed, see the log.

## Several threads at once

Each run has a folder of its own there and here, so files cannot collide. What is shared:

- **Cores.** Guests divide what the server's main run leaves. Before a batch, look at `costs`:
  runs with `...` for an exit code are going on. Keep all workers together at the number of
  cores or below; more only makes everybody slower, and a batch may then run out of its time.
- **The server's end.** It is set when the server starts; nobody can extend it.
- **Starting one.** Two threads that both find none up may both start one. Look at `up` and `costs`
  just before `run`, agree with the coordinator, and only have one server of 64 cores up at a time.
- **Seconds.** Processor times are only comparable between games that ran side by side.
