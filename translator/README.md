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
`fs/__verify__.spec` for the fixed schedule.

Methods can use `IF predicate:`, optional `ELSE:`, and early `RETURN`.
Read shared fields into locals before using them in an `IF` condition.
`make run` compiles once and checks every feasible branch sequence independently;
it does not explore alternative thread schedules.

`make translate` also emits per-path entry modules in `build/generated/paths/`.
`Path_P1B1_P1B2.hs` selects branch 1 on the first visit to decision point 1
and branch 2 on the second visit. Point numbers identify `IF` statements;
branch 1 means true and branch 2 means false. These modules share the generated
`Main` and are not separately compiled by `make run`. An entry can be loaded
with `:add build/generated/paths/Path_P1B1_P1B2.hs` in `cabal repl
exe:int-token-proof`, then run with `Path_P1B1_P1B2.main`.

`make test CASE=Schedule` translates and proves the passing fixture under
`translator/test/schedule/`. It also checks process selection, completion,
and preservation of object identities and private properties on generated code.
`make test CASE=File` checks empty writes, overwrites, and extension past EOF
against the generated `File.hs`. `make test` includes both suites alongside the
primitive tests.

The translator accepts initializer expressions over earlier properties and
process entries with straight-line calls to the shared object's methods.
Within a method, each `self.<property>` assignment produces a new receiver
version; existing `let` bindings still refer to their earlier values. Each
method path must end in `RETURN`.

`globals` supports one shared object and one process type, with any number of
instances of that process type. `START` must immediately precede a `JOIN` with
the same targets; the pair runs the model's fixed round-robin schedule. Other
statement forms are not yet supported.
