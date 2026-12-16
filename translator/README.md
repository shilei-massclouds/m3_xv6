# Spec translator

Run `make translate` from the repository root to translate `fs/*.spec` to
`build/generated/`. The translator uses the Python 3.10+ standard library and
reads its Haskell entry point template from `library/templates/Main.hs.in`.
`__verify__.spec` becomes `Main.hs`; other basenames get an uppercase first
letter, with the rest of the name unchanged.

`make` (or `make build`) translates and compiles the project. `make run`
translates, compiles, and runs its proof. Run `make translate` first if
invoking Cabal directly to build the executable.
`fs/file.spec` models a write at the current offset. It preserves the prefix
and any untouched suffix, extends the file if needed, and advances the offset
by the number of bytes written. `make run` proves the postcondition in
`fs/__verify__.spec` separately on each feasible path. The current unlocked
example has 73 paths: 7 prove the postcondition and 66 refute it. Any refuted
or inconclusive path makes the command exit unsuccessfully after reporting the
totals.

Methods can use `IF predicate:`, optional `ELSE:`, and early `RETURN`.
Each read or write of the shared receiver is a scheduling point; a statement
cannot perform more than one shared access. For example, write
`let offset = self.offset` before using `offset` in a calculation or `IF`.
The local holds a value snapshot, not a reference to a shared field. Pure local
statements, `IF` decisions, and method returns do not add scheduling points.
`IF` still explores its true and false arms under separate symbolic constraints.

`make run` compiles one verifier, then enumerates schedules in that executable.
For each path, it asks the solver whether the assumptions and path conditions
can hold while the postcondition is false. An unsatisfiable query proves that
path; a satisfiable query supplies concrete counterexample inputs. These inputs
are a witness to failed verification, not samples used to establish a proof.
For the first counterexample, it prints the shared accesses as one spec statement
per line, prefixed with the process name and followed by the source location:

```text
Proc0: let offset = self.offset  (file.spec:10)
Proc1: let offset = self.offset  (file.spec:10)
Proc0: self.offset = new_offset  (file.spec:13)
Proc1: self.offset = new_offset  (file.spec:13)
```

The display uses the spec text embedded at translation time and omits pure local
operations and branch decisions. It also prints a solver model and saves the
complete path to a new file under `build/replays/`, with one decision per line.
It prints a short command to check just that path:

```text
Replay: make run REPLAY_FILE='build/replays/counterexample12345-0.replay'
```

Each counterexample gets a unique filename, so later runs preserve earlier
replays. These files are ignored by Git and retained by `make clean`.
Replay fixes the branch choices and shared-access order; the solver still checks
the path symbolically and may produce different counterexample input values.
The inline `make run REPLAY='…'` form remains available. Use either `REPLAY_FILE`
or `REPLAY`, not both. When invoking the executable directly, use
`--replay-file FILE` or `--replay 'DECISION ...'`.

Trace tokens such as `P1B2` select the false arm of decision point 1 (branch 1 is
true); tokens such as `Proc0:file.spec:9:read-content` select the next shared
access. The translator does not emit separate per-path modules; `make clean`
removes old generated modules from previous versions.

`make test CASE=Schedule` checks nested branches, mixed verification results,
process selection, completion, and preservation of object identities and
private properties using the fixture under `translator/test/schedule/`.
`make test CASE=File` checks empty writes, overwrites, and extension past EOF
against the generated `File.hs`. It also checks the 73 paths, both serial
orders, and replay of a lost update. `make test` includes both suites alongside
the primitive tests.

The translator accepts initializer expressions over earlier properties and
process entries with straight-line calls to the shared object's methods.
Within a method, each `self.<property>` assignment produces a new receiver
version; existing `let` bindings still refer to their earlier values. Each
method path must end in `RETURN`.

`globals` supports one shared object and one process type, with any number of
instances of that process type. `START` must immediately precede a `JOIN` with
the same targets; the pair explores every order of the shared accesses that
preserves each process's program order. Process properties are private to their
thread inside that region and are available to the main verifier outside it.
The current subset does not support object-valued fields or parameters,
locally constructed composite objects, or locks.
