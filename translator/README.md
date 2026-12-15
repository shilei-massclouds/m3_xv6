# Spec translator

Run `make translate` from the repository root to translate `fs/*.spec` to
`build/generated/`. The translator uses the Python 3.10+ standard library and
reads its Haskell entry point template from `library/templates/Main.hs.in`.
`__verify__.spec` becomes `Main.hs`; other basenames get an uppercase first
letter, with the rest of the name unchanged.

`make build-generated` compiles the translation; `make run-generated` also
runs its proof. `make run` still uses the handwritten `build/main/` sources.
The simplified `fs/file.spec` returns the length of its input without changing
the file. The full write postcondition in `fs/__verify__.spec` is kept as-is,
so the current translated proof is expected to report a counterexample.

The first version accepts initializer expressions over earlier properties,
methods consisting of a single `RETURN` expression, and process entries with
straight-line calls to the shared object's methods. It supports one shared
object and one process type in `globals`, with any number of instances of that
process type. `START` must immediately precede a `JOIN` with the same targets;
the pair runs the model's fixed round-robin schedule. Other statement forms
are not yet supported.
