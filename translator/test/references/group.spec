import "item.spec"

props:
    items: [Item] = newList(3, newItem())
    seeded: [Item] = newList(3, [
        newItem(newInt(), 5, True),
        newItem(newInt(), 9, False),
        newItem(newInt(), 12, True)
    ])
    initialized: [Item] = newList(2, newItem(newInt(), 4, True))
    explicit: [Item] = newList([
        newItem(newInt(), 2, False),
        newItem(newInt(), 6, True)
    ])
    literal: [Item] = [
        newItem(newInt(), 8, False),
        newItem(newInt(), 10, True)
    ]

refs:
    ItemRef: ListItemRef<Item, self.items, Int>
    SeededRef: ListItemRef<Item, self.seeded, Int>
    InitializedRef: ListItemRef<Item, self.initialized, Int>
    ExplicitRef: ListItemRef<Item, self.explicit, Int>
    LiteralRef: ListItemRef<Item, self.literal, Int>

first() -> ItemRef:
    let found = self.items.find(\item -> item.count == 0)
    IF Just(ref) == found:
        RETURN ref
    ensures(False)

lookup(target: Int) -> ItemRef:
    let found = self.items.find(\item -> item.value == target)
    IF Just(ref) == found:
        RETURN ref
    let fallback = self.items.find(\item -> item.count == item.count)
    IF Just(ref) == fallback:
        RETURN ref
    ensures(False)

set(ref: ItemRef, value: Int, count: Int, flag: Bool):
    ref.value = value
    ref.count = count
    ref.flag = flag

valueOf(ref: ItemRef) -> Int:
    let result = ref.value
    RETURN result

countOf(ref: ItemRef) -> Int:
    let result = ref.count
    RETURN result

flagOf(ref: ItemRef) -> Bool:
    let result = ref.flag
    RETURN result

bump(ref: ItemRef, delta: Int) -> Int:
    let previous = ref.value
    ref.value = previous + delta
    RETURN previous

copy(ref: ItemRef) -> ItemRef:
    RETURN ref

aliasWrite(ref: ItemRef, replacement: Int) -> Int:
    let local = ref
    let previous = local.value
    local.value = replacement
    RETURN previous

pair(ref: ItemRef) -> (Int, ItemRef):
    let value = ref.value
    RETURN (value, ref)

markAndRead(target: Int, value: Int, count: Int, flag: Bool) -> Bool:
    let found = self.items.find(\item -> item.value == target)
    IF Just(ref) == found:
        ref.value = value
        ref.count = count
        ref.flag = flag
        let readValue = ref.value
        let readCount = ref.count
        let readFlag = ref.flag
        ensures(readValue == value)
        ensures(readCount == count)
        ensures(readFlag == flag)
        RETURN True
    RETURN False

seededFlag(match: Int) -> Bool:
    let found = self.seeded.find(\item -> item.count == match)
    IF Just(ref) == found:
        let flag = ref.flag
        RETURN flag
    RETURN False

seededTrueCount() -> Int:
    let found = self.seeded.find(\item -> item.flag == True && item.count == 5)
    IF Just(ref) == found:
        let count = ref.count
        RETURN count
    RETURN -1

initializedCount() -> Int:
    let found = self.initialized.find(\item -> item.flag == True && item.count == 4)
    IF Just(ref) == found:
        let count = ref.count
        RETURN count
    RETURN -1

explicitCount() -> Int:
    let found = self.explicit.find(\item -> item.flag == True)
    IF Just(ref) == found:
        let count = ref.count
        RETURN count
    RETURN -1

literalCount() -> Int:
    let found = self.literal.find(\item -> item.flag == True)
    IF Just(ref) == found:
        let count = ref.count
        RETURN count
    RETURN -1
