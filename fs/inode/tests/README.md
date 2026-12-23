# Inode spec tests

The positive contract for `Inode` is `../__verify__.spec`. Files in this
directory are intentionally invalid scenarios and must produce a complete
`refuted` result. Supporting process or object models belong under
`tests/support/` so that only top-level `tests/*.spec` files are executed as
test entries.

Run these tests explicitly with:

```text
make spec-test OBJ=fs/inode
```

`write_without_lock.spec` refutes through the torn-write assertion inside
`Inode.write`. `read_without_lock.spec` is temporarily disabled: it relied on
the `ensures(is_held)` ownership check, which was removed when `AtomicBool`
was reduced to `swap`/`store` and lock ownership moved out of the primitive.
Re-enable it once an owner field is reintroduced at the `SpinLock` layer.
