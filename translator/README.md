# Spec translator

Run `make translate` from the repository root to translate `fs/*.spec` to
`build/generated/`. The translator uses the Python 3.10+ standard library and
reads its Haskell entry point template from `library/templates/Main.hs.in`.
`__verify__.spec` becomes `Main.hs`; other basenames get an uppercase first
letter, with the rest of the name unchanged.

`make` (or `make build`) translates and compiles the project. `make run`
translates, compiles, and runs its proof. Run `make translate` first if
invoking Cabal directly to build the executable.
The simplified `fs/file.spec` returns the length of its input without changing
the file. The full write postcondition in `fs/__verify__.spec` is kept as-is,
so the current translated proof is expected to report a counterexample.

`make test CASE=Schedule` translates and proves the passing fixture under
`translator/test/schedule/`. It also checks process selection, completion,
and preservation of object identities and private properties on generated code.
`make test` includes this suite alongside the primitive tests.

The first version accepts initializer expressions over earlier properties,
methods consisting of a single `RETURN` expression, and process entries with
straight-line calls to the shared object's methods. It supports one shared
object and one process type in `globals`, with any number of instances of that
process type. `START` must immediately precede a `JOIN` with the same targets;
the pair runs the model's fixed round-robin schedule. Other statement forms
are not yet supported.
