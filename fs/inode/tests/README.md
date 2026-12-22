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
