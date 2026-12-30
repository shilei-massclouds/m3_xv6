from __future__ import annotations

import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
TRANSLATE = ROOT / "translator" / "translate.py"

ITEM = """\
props:
    value: Int = newInt()
    count: Int = 0
    flag: Bool = False
"""

OTHER = """\
props:
    label: String = newString()
"""

GROUP_METHODS = """\
first() -> ItemRef:
    let found = self.items.find(\\item -> item.count == item.count)
    IF Just(ref) == found:
        RETURN ref
    assert(False)

writeCount(ref: ItemRef, count: Int):
    ref.count = count
"""


def group_spec(initializer, methods=GROUP_METHODS, imports=()):
    import_lines = "".join(f'import "{name}"\n' for name in imports)
    return (
        f"{import_lines}\n"
        "props:\n"
        f"    items: [Item] = {initializer}\n\n"
        "refs:\n"
        "    ItemRef: ListItemRef<Item, self.items, Int>\n\n"
        f"{methods}"
    )


def cache_spec():
    return """\
import "group.spec"

props:
    inner: Group = newGroup()
"""


def verify_spec(main_body):
    return (
        "globals:\n"
        "    cache: Cache = newCache()\n\n"
        "main():\n"
        f"{textwrap.indent(textwrap.dedent(main_body).strip(), '    ')}\n"
    )


def spec_files(initializer, *, item=ITEM, other=None, main_body="assert(True)", methods=GROUP_METHODS):
    files = {
        "item.spec": item,
        "group.spec": group_spec(initializer, methods=methods, imports=("item.spec",)),
        "cache.spec": cache_spec(),
        "__verify__.spec": verify_spec(main_body),
    }
    if other is not None:
        files["other.spec"] = other
    return files


class TranslateErrorTests(unittest.TestCase):
    def translate(self, files):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "spec"
            source.mkdir()
            for name, content in files.items():
                (source / name).write_text(textwrap.dedent(content), encoding="utf-8")
            return subprocess.run(
                [sys.executable, str(TRANSLATE), str(source), str(root / "out")],
                text=True,
                capture_output=True,
                check=False,
            )

    def assert_translate_error(self, files, message):
        result = self.translate(files)
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn(message, result.stderr)

    def test_list_elements_must_match_declared_count(self):
        self.assert_translate_error(
            spec_files("newList(2, [newItem(), newItem(), newItem()])"),
            "list initializer has 3 elements, expected 2",
        )

    def test_empty_lists_are_rejected(self):
        for initializer in ("[]", "newList([])"):
            with self.subTest(initializer=initializer):
                self.assert_translate_error(
                    spec_files(initializer),
                    "lists must contain at least one initializer",
                )

    def test_list_element_constructor_must_match_element_type(self):
        self.assert_translate_error(
            spec_files("newList(1, newOther())"),
            "expected newItem(...) as list element constructor",
        )

    def test_list_element_constructor_arity_is_checked(self):
        self.assert_translate_error(
            spec_files("newList(1, newItem(7))"),
            "newItem expects 0 or 3 property arguments",
        )

    def test_list_element_constructor_argument_type_is_checked(self):
        self.assert_translate_error(
            spec_files("newList(1, [newItem(newString(), 1, True)])"),
            "Item.value expects Int, got String",
        )

    def test_main_unknown_reference_field_is_rejected(self):
        self.assert_translate_error(
            spec_files(
                "newList(1, newItem())",
                main_body="""\
                let ref = global.cache.inner.first()
                let value = ref.missing
                assert(True)
                """,
            ),
            "unknown Item field: missing",
        )

    def test_main_reference_list_field_is_rejected(self):
        item = """\
import "other.spec"

props:
    value: Int = newInt()
    count: Int = 0
    flag: Bool = False
    others: [Other] = [newOther()]
"""
        self.assert_translate_error(
            spec_files(
                "[newItem()]",
                item=item,
                other=OTHER,
                main_body="""\
                let ref = global.cache.inner.first()
                let value = ref.others
                assert(True)
                """,
            ),
            "reference field access requires a scalar field: others",
        )

    def test_main_reference_object_field_is_rejected(self):
        item = """\
import "other.spec"

props:
    value: Int = newInt()
    count: Int = 0
    flag: Bool = False
    child: Other = newOther()
"""
        self.assert_translate_error(
            spec_files(
                "[newItem()]",
                item=item,
                other=OTHER,
                main_body="""\
                let ref = global.cache.inner.first()
                let value = ref.child
                assert(True)
                """,
            ),
            "unsupported reference field type: Other",
        )

    def test_main_null_reference_field_is_rejected(self):
        self.assert_translate_error(
            spec_files(
                "newList(1, newItem())",
                main_body="""\
                let value = NullRef.value
                assert(True)
                """,
            ),
            "unsupported field access in main(): value",
        )

    def test_main_method_argument_uses_constructor_types(self):
        self.assert_translate_error(
            spec_files(
                "newList(1, newItem())",
                main_body="""\
                let ref = global.cache.inner.first()
                global.cache.inner.writeCount(ref, newString())
                assert(True)
                """,
            ),
            "writeCount argument expects Int, got String",
        )

    def test_main_model_constructor_argument_type_is_checked(self):
        self.assert_translate_error(
            spec_files(
                "newList(1, newItem())",
                main_body="""\
                let item = newItem(newString(), 1, True)
                assert(True)
                """,
            ),
            "newItem property value expects Int, got String",
        )

    def test_reference_owner_needs_unique_path(self):
        files = spec_files("newList(1, newItem())")
        files["root.spec"] = """\
import "group.spec"

props:
    left: Group = newGroup()
    right: Group = newGroup()
"""
        files["__verify__.spec"] = """\
globals:
    root: Root = newRoot()

main():
    assert(True)
"""
        self.assert_translate_error(
            files,
            "reference owner Group has no unique path from Root",
        )

    def test_multiple_globals_use_implicit_container(self):
        files = {
            "item.spec": ITEM,
            "__verify__.spec": """\
globals:
    left: Item = newItem()
    right: Item = newItem()
    items: [Item] = newList(2, newItem())

refs:
    ItemRef: ListItemRef<Item, self.items, Int>

main():
    let value = global.left.value
    assert(value == value)
""",
        }
        result = self.translate(files)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_union_list_like_current_and_main_if_translate(self):
        files = {
            "reg.spec": "union Reg = EmptyReg | Int | String\n",
            "bag.spec": """\
props:
    files: [Int] = newList(2, 0)

list-like:
    files

size() -> Int:
    RETURN self.len()
""",
            "worker.spec": """\
current:
    reg: Reg = Reg.emptyReg()
    bag: Bag = newBag()

entry():
    current.reg.setInt(3)
    let n = current.reg.toInt()
    assert(n == 3)
    current.bag[1] = 4
""",
            "dummy.spec": "props:\n    v: Int = 0\n",
            "__verify__.spec": """\
global:
    dummy: Dummy = newDummy()

main():
    let w = newWorker()
    w.reg.setInt(7)
    START w
    JOIN w
    let n = w.reg.toInt()
    assert(n == 3)
    assert(w.bag.len() == 2)
    if n >= 0:
        let x = w.bag[1]
        assert(x == 4)
    else:
        assert(n < 0)
""",
        }
        result = self.translate(files)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_main_process_local_write_after_start_is_rejected(self):
        files = {
            "reg.spec": "union Reg = EmptyReg | Int | String\n",
            "worker.spec": """\
current:
    reg: Reg = Reg.emptyReg()

entry():
    current.reg.setInt(1)
""",
            "dummy.spec": "props:\n    v: Int = 0\n",
            "__verify__.spec": """\
global:
    dummy: Dummy = newDummy()

main():
    let w = newWorker()
    START w
    JOIN w
    w.reg.setInt(2)
    assert(True)
""",
        }
        self.assert_translate_error(files, "process local state is read-only after START")

    def test_lowercase_if_body_rejects_state_changes(self):
        files = {
            "worker.spec": """\
current:
    x: Int = newInt()

entry():
    if current.x == 0:
        current.x = 1
""",
            "dummy.spec": "props:\n    v: Int = 0\n",
            "__verify__.spec": """\
global:
    dummy: Dummy = newDummy()

main():
    let w = newWorker()
    START w
    JOIN w
    assert(True)
""",
        }
        self.assert_translate_error(files, "lowercase if body is read-only")

    def test_supported_list_forms_translate(self):
        files = spec_files(
            "newList(2, [newItem(newInt(), 1, False), newItem(newInt(), 2, True)])"
        )
        files["group.spec"] = (
            'import "item.spec"\n\n'
            "props:\n"
            "    items: [Item] = newList(2, [newItem(newInt(), 1, False), newItem(newInt(), 2, True)])\n"
            "    implicit: [Item] = newList([newItem()])\n"
            "    literal: [Item] = [newItem()]\n"
            "    repeated: [Item] = newList(2, newItem(newInt(), 3, True))\n\n"
            "refs:\n"
            "    ItemRef: ListItemRef<Item, self.items, Int>\n"
        )
        result = self.translate(files)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
