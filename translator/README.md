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

`make test CASE=Schedule` translates and proves the passing fixture under
`translator/test/schedule/`. It also checks process selection, completion,
and preservation of object identities and private properties on generated code.
`make test CASE=File` checks empty writes, overwrites, and extension past EOF
against the generated `File.hs`. `make test` includes both suites alongside the
primitive tests.

The translator accepts initializer expressions over earlier properties, methods
with straight-line `let` bindings and `self.<property>` assignments followed
by a final `RETURN`, and process entries with straight-line calls to the
shared object's methods. Each assignment produces a new receiver version;
existing `let` bindings still refer to their earlier values.

`globals` supports one shared object and one process type, with any number of
instances of that process type. `START` must immediately precede a `JOIN` with
the same targets; the pair runs the model's fixed round-robin schedule. Other
statement forms are not yet supported.
