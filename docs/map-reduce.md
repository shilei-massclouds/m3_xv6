# Map-Reduce Verification

The generated verifier supports independent verification of each feasible
path. The generated executable is compiled once and then reused by multiple
worker processes.

## Flow

```text
generated verifier --list-tasks
        ↓
replay task files
        ↓
independent verifier processes
        ↓
reduced result
```

The planner uses the existing `Paths` decisions and checks path feasibility.
Each task is stored as a replay decision sequence under:

```text
build/map-reduce/<object>/tasks/task-XXXX.replay
```

The worker replays exactly one task and performs the ordinary proof checks.
The reducer reports the whole verification as successful only when every task
is `Proved`.

## Usage

```text
make run OBJ=fs/file MAX_STEPS=96 JOBS=4
```

`JOBS` controls the number of worker processes and defaults to `1`. A replay
run using `REPLAY` or `REPLAY_FILE` keeps the existing single-path behavior.

The reducer follows these rules:

- any `Refuted` task makes the whole run fail;
- `Incomplete`, `Stalled`, or `Inconclusive` tasks prevent success;
- only an all-`Proved` task set returns success.

