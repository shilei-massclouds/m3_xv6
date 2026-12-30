# Spec translator

Run `make` or `make build` from the repository root to translate and compile the
selected spec. `make run` also executes the verifier; `make translate` only
generates its sources and Cabal files. The verification targets accept
`OBJ=<directory>` and default to `OBJ=fs/file`. Use `make run OBJ=fs/inode` to
verify the Inode model. `make test` uses its own infrastructure fixtures
independently of `OBJ`; `make spec-test OBJ=fs/file` runs the object's negative
`.spec` tests.

The translator reads `<OBJ>/__verify__.spec`, the other specs in that directory,
recursively follows top-level imports such as `import "../inode/inode.spec"`,
and includes the referenced `sync/*.spec` models. Imports are resolved relative
to the importing file, and each imported spec is emitted once. It uses the
Python 3.10+ standard library.
`__verify__.spec` becomes `Main.hs`; other files use the type spelling declared
in properties, globals or process constructors, or capitalize the parts of the
filename separated by underscores. Thus `sync/spinlock.spec` becomes `SpinLock`
and `proc_writer.spec` becomes `ProcWriter`. The Haskell entry point
template is `library/templates/Main.hs.in`. The generated verifier and its
module list are isolated by object (for example, `build/generated/fs/inode/`)
and use the shared library defined in `m3-xv6-proof.cabal`.

## Independent verification scenarios

The common entry can declare a shared initial state and a list of independent
scenarios, as in `fs/file/__verify__.spec`:

```text
globals:
    file: File = newFile()

scenario:
    race_writers
```

Each name selects `__verify__/<name>.spec`, containing a single `main()`.
The entry's `atomic:` registry and `globals:` are shared by all scenarios.
Every scenario starts from the same symbolic initial Global, not from the
previous scenario's final state or path premises. Processes are constructed
locally, for example:

```text
main():
    let proc0 = newProcWriter()
    let proc1 = newProcWriter()
    START proc0, proc1
    JOIN proc0, proc1
    assert(...)
```

Local processes are not fields of Global. START/JOIN selects the local process
names, including processes of different types. JOIN makes their completed
private properties available under the same names. A local process may only
be started once. Each type has its own entry pc; all types share the immutable
program for accessing the shared object. The scheduler threads the shared state
and the private process machines separately.

The translator builds one executable. A `scenario:<name>` decision at the
start of the trace identifies the scenario for MapReduce and replay. The
runner reports each scenario's path counts and the combined totals; every
scenario must have reachable paths and every checked path must prove. A replay
worker reconstructs the common symbolic initial state independently. The
legacy `globals:` and `main():` form with global process fields remains
supported for existing infrastructure fixtures.

Models with `entry()` are processes and declare their private fields under
`current:` (or the older `locals:` spelling); process entry code and shared
object methods access the current process's private fields as `current.field`.
Models without `entry()` are shared objects and declare their fields under
`props:`; their methods access the receiver as `self.field`. Shared object
methods, process entries and `main()` can access the shared root object
through `global.<root>`, for example `global.inode` or `global.file`. `main()`
reads a process's private fields through the process handle, for example
`proc.ret`. All process types in a verification must declare exactly the same
private fields, types, order and initializers; shared methods can therefore
type-check `current.field` without knowing which process type called them.

## Instructions and execution position

Each process retains `steps`, an immutable instruction program covering its
entry and the methods it calls. Processes share the generated program, but own
separate `machine` states: a pc (`cursor`), Running/BusyCheck status, a call
stack, locals/arguments and an instruction count. `proc.cursor` exposes the same pc as `proc.machine.cursor`.
Calls push a frame with the return address and destination; returns restore the
caller. Process private fields (`current.field`) travel with call frames and
are copied back on return, so a shared object method can read and write them
without adding a scheduling point. Nested receiver paths are encoded in the compiled instruction targets,
so the pc also tracks progress inside `File.write` and `SpinLock.acquire`.

Methods support `let`, shared-field assignments, nested method calls, `IF` with
optional `ELSE`, and early `RETURN`. Methods with a return type must return on
every path; methods without one return `()` implicitly. `Bool` arguments,
results and the literals `True`/`False` are supported. Calls must occupy their
own statement or the whole right side of `let`. A method call must name its
receiver explicitly, for example `self.method(...)` in a shared object method
or `global.object.method(...)` in a process entry or `main()`; implicit self
calls such as `method(...)` are rejected. Composite properties use their
model's constructor, for example `lock: SpinLock = newSpinLock()`.

Model constructors accept either no arguments, using the declared property
initializers, or one argument per property in declaration order, for example
`newDentry(newString(), 2)`. Object lists can be initialized homogeneously with
`newList(N, newItem(...))`, where the same constructor call is evaluated once
per element, or element by element with
`newList(N, [newItem(...), newItem(...), ...])`. The explicit list form may also
omit `N` (`newList([...])`) or use a list literal (`[...]`), in which case the
count is the number of entries. Explicit element counts must match `N`.

Each shared primitive read/write is a scheduling point. A statement cannot
perform multiple shared accesses: first use `let offset = self.offset`, then
calculate with `offset`. Locals hold snapshots. Pure calculations, branches,
calls and returns execute normally but do not introduce scheduling choices.
Symbolic `IF` conditions explore both feasible arms. A statically false arm is
omitted, which avoids expanding impossible spin retries.

`assert(predicate)` in a method or process entry checks the local values at
that instruction. Read any shared fields into locals first. The check is not a
scheduling point: execution continues where the assertion holds, while a
feasible failure stops that path immediately and records the source location
for replay. An `assert` in `main()` checks the entry spec's postcondition.

Lowercase `if condition:` uses static or snapshot values only and does not
split verification paths; `if condition: assert(P)` is equivalent to the
guarded assertion `condition => P`, so a false condition leaves the branch
untaken. Lowercase `if` bodies are read-only: only local `let`, `assert`, and
nested lowercase `if` are allowed. `else:` is supported. Uppercase `IF` in
methods/entries remains the symbolic state-splitting instruction and is not
allowed in `main()`.

`union Name = Variant | ...` supports `Int`, `String`, and nullary tag
variants. For example, `union Reg = EmptyReg | Int | String` provides
`Reg.emptyReg()`, `Reg.Int(value)`/`Reg.String(value)`, and checked accessors
`toInt()`/`toString()`. Accessing the wrong variant or the empty state fails
the current path with an assertion at the source location. Setters such as
`reg.setInt(x)` and `reg.setString(x)` write back to a field or local variable.

A shared object model can declare `list-like:` naming one of its list
properties. The model then supports `.len()` and `[index]` as a list view of
that property, in methods and on process-local handles in `main()`.

## Atomic operation registry

An optional `atomic:` section before `globals:` in `__verify__.spec` lists
the operations that may be treated as atomic in this verification:

```text
atomic:
    IntToken.*
    StringToken.*
    AtomicBool.*
    Inode.{write, read}
```

`Type.*` registers every method on a type. `Type.method` and
`Type.{method, method}` register only the named methods. This is a trusted
declaration, not a proof or a lock. Primitive types use the wildcard form.
Primitive token expressions already execute as indivisible value operations.
`AtomicBool.*` documents the built-in scheduling granularity:
each `swap` and `store` is one scheduling point.
A call to a registered composite method is one scheduling point at its call
site: the verifier still explores its symbolic branches and checks assertions,
but does not schedule another thread until it returns. Its internal instructions still count
toward the step limit. A notification is delivered on completion; an atomic
body that would block cannot complete as one step and is reported as stalled.

Leave a method unregistered when verifying it against interleavings. Inode's
`write` and `read` may be registered by a higher-level verification after they
have been proved, while `size` remains expanded until it is explicitly proved.
`File.*` and `SpinLock.*` are absent from `fs/file/__verify__.spec`, so the verifier
continues exploring `File.write` and can schedule other threads while a lock
acquisition waits.

## AtomicBool and spinlocks

`Primitives.AtomicBool` implements `newAtomicBool()` (initially `False`),
`swap(value)` (returns the previous Boolean), and `store(value)` (void).
Each swap is one atomic read/modify/write scheduling point; each store is one
write scheduling point. Updates preserve the atomic object's identity and pass
symbolic state explicitly instead of using a mutable Haskell reference.

`SpinLock` is compiled from ordinary spec code in `sync/spinlock.spec`:

```text
acquire():
    LABEL: L_Again
    let old = self.flag.swap(True)
    IF old == True:
        SUSPEND BusyCheck, L_Again

release():
    self.flag.store(False)
    RESUME BusyCheck
```

`LABEL:`, `SUSPEND BusyCheck, label` and `RESUME BusyCheck` are the spec's
directives to the verifier, not concurrent operations: they are atomic and
introduce no scheduling point of their own, and no slot separates a directive
from the statement before it.

`LABEL:` names a position inside a method. `SUSPEND BusyCheck, label` parks the
executing process (sets it to BusyCheck) and, once woken, resumes it at that
label. `RESUME BusyCheck` folds a global wake into the preceding statement, so
`store(False)` followed by `RESUME` is one atomic "store and wake" step. A held
flag therefore makes `swap(True)` return `True` and the `IF` parks the process;
a free flag returns `False` and the acquire completes.

Notification is global, including waiters on unrelated
AtomicBool objects; there are no versions, watched targets or waiting
collections. Woken processes keep their pcs and must actually retry the swap
before proceeding. A failed retry returns to BusyCheck without issuing another
notification. Ordinary `store` and `swap` do not wake processes. Finished
processes remain finished.

`current` is reserved and cannot be shadowed by a parameter/local or stored as
a spec value. With a field, `current.field` reads or writes the executing
process's private `locals:` field; this is a pure local access and does not
create a scheduling point.

A lock does not combine its critical section into one instruction. The
scheduler still explores individual accesses inside it, including another
process's failed acquire attempt between the holder's writes. The current
`fs/file/file.spec` acquires the lock before reading content and offset, keeping
the full read/compute/write sequence inside the critical section. The next
successful writer therefore reads the previous writer's updated state.

## Step limit and proof results

`make run` defaults to **48 instructions per path, summed across processes**.
Use `make run MAX_STEPS=80` to change it, or `--max-steps 80` when invoking the
executable. This counts shared accesses, pure calculations, branches, assertions,
calls, returns and generated control jumps. It is not a count of spec lines
or thread switches. It also bounds loops with no shared access. Finishing on
the final allowed instruction succeeds; needing another instruction stops the
path. A later START/JOIN uses the accumulated counts already in the processes.

A feasible prefix that reaches the step limit is reported as `incomplete` (`StepLimitReached`),
and its postconditions are not evaluated. It never counts as proved. A refuted,
incomplete, stalled or inconclusive path makes the command exit unsuccessfully. Bounded
exploration makes no claim about executions beyond the limit or fairness.
If selected processes remain unfinished but all are BusyCheck, the path is
reported as `stalled` (`WaitingStalled`) rather than completed or step-limited.
Its postconditions are not evaluated. The first stalled trace is displayed and
saved for replay when there is no postcondition counterexample.
At 48 steps the File example has 15 paths, all proved. The Inode example
uses a spinlock and checks the final contents based on which calls actually
wrote bytes. Paths where neither call writes must leave the contents unchanged.

The verifier enumerates schedules in one executable. For each complete path,
the solver checks whether assumptions and path conditions permit the
postcondition to be false. Unsatisfiability proves that path; satisfiability
gives concrete counterexample inputs. These inputs witness a failure; they
are not samples used to establish the proof.

## Counterexamples and replay

For a refuted spec, the first counterexample at each failure site displays
shared accesses as spec statements. This excerpt is from the earlier File version that read offset
before acquiring the lock:

```text
Proc0: let offset = self.offset  (file.spec:11)
Proc1: let offset = self.offset  (file.spec:11)
Proc0: self.offset = new_offset  (file.spec:15)
Proc1: self.offset = new_offset  (file.spec:15)
```

The display includes accesses in nested methods and omits pure instructions
and branch decisions. The solver model follows it. The complete decision trace
is saved under `build/replays/`, one decision per line:

```text
Replay: make run OBJ=fs/file MAX_STEPS=48 REPLAY_FILE='build/replays/counterexample12345-0.replay'
```

Unique filenames preserve earlier replays. Git ignores these files and
`make clean` retains them. Replay fixes branch choices and the shared-access
order; it still checks the chosen path symbolically. Use the printed step
limit to reproduce the same exploration boundary. Legacy inline
`make run REPLAY='…'` also works. Specify either REPLAY_FILE or REPLAY.
The executable accepts `--replay-file FILE` or `--replay 'DECISION ...'`.

`P1B2` selects the false arm of decision point 1 (B1 is true).
`Proc0:spinlock.spec:7:swap` selects one shared swap attempt; the `IF` that
follows it parks the process (BusyCheck) or continues. Skipped waiting processes
add no replay decisions. The translator emits one set of modules,
not a module per path.

## Tests and current subset

`make test` runs Primitive, translator error-fixture, and
translator-infrastructure tests. Run
`make -C translator test` for the generated-code fixtures, or select
`CASE=Schedule`, `CASE=SpinLock` or `CASE=AtomicCalls`. Object-level
verification does not use a handwritten Haskell test suite. Run its `.spec`
counterexamples explicitly with `make spec-test OBJ=fs/file` or
`make spec-test OBJ=fs/inode`; this translates and executes every top-level
`<OBJ>/tests/*.spec` and requires each one to produce a complete `refuted`
result. `make test-all` runs `make test`, verifies every discovered object
`__verify__.spec`, and then runs all object-level `.spec` test directories.
Library objects are selected separately, for example
`make -C library test CASE=AtomicBool` or `CASE=Steps`.

The remaining Haskell suites check atomic state/identity, explicit nested pcs,
deferred one-shot jumps, stack reuse, local-only loops, exact step bounds,
process selection, replay, counters and lock behavior. Object behavior belongs
to the object's `.spec` files: `<OBJ>/__verify__.spec` contains its positive
contract, while `<OBJ>/tests/*.spec` contains intentionally invalid scenarios.

Globals support one shared root object and one process type, with any number
of instances. A single shared object keeps the direct root-object form.
Multiple shared fields (including object lists such as `root_dirents: [Dentry]`)
are collected into an implicit Haskell `Global` record with one field per
`globals:`/`global:` entry; methods and `main()` address them directly as
`global.file_table`, `global.inode_table`, and so on. An optional `refs:`
section after `globals:`/`global:` declares references into an implicit global
list, for example `DentryRef: ListItemRef<Dentry, self.root_dirents, Int>`.
START must immediately precede JOIN with the same targets.
Properties can contain nonrecursive composite objects at fixed receiver paths;
object-valued parameters/returns, arbitrary object aliases, and locally
constructed composite objects are not supported. Process locals remain
private and available to the main verifier outside the scheduled region. An
entry can assign to its own locals, for example
`current.ret = global.inode.write(current.msg, current.offset)`. The assignment
does not add a scheduling point; any shared accesses by the call still do.
Shared object methods may also read or write `current.field` and `global.<root>`
for the executing process and shared root. After JOIN, the main verifier sees
the completed process's updated locals.

In `main()`, `let result = global.object.method(...)` binds a method's return
value. A standalone `global.object.method(...)` discards the return value.
Both forms call a method on the shared root object sequentially outside the
scheduled region and carry the updated object into subsequent statements.
Method calls cannot be nested in other expressions. Constructor calls such as
`newInt()`, `newString()`, or `newModel(...)` may be written directly as method
arguments, `let` initializers, and inside `assert` expressions; their symbolic
allocations are lifted ahead of the enclosing statement.

`main()` can also read scalar fields directly: a reference's scalar field such
as `ref.value` selects that field from the referenced item in its declared
object list, and `global.<root>...` reads scalar properties through nested
objects (including `String.len`). Process handles expose completed private
fields and `id`. List fields, object-valued fields, and invalid or null
references cannot be read directly this way and must go through methods.

In `main()`, lowercase `if condition:` with `assert(...)` checks each assertion
under the symbolic guard `condition`; a false condition leaves the branch
untaken without splitting the path. `if`/`else` branches are read-only.
`main()` supports generic process-local paths: before `START`, scalar and union
fields can be assigned or updated through setters, updating both the process
record and its initial machine frame; after `JOIN`, process-local fields,
list-like objects, and union accessors can be read but not modified. List-like
objects support `.len()` and `[index]`; direct field writes and arbitrary
process-local model method calls are not supported in `main()`.
