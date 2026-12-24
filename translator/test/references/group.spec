import "item.spec"

props:
    items: [Item] = newList(3, newItem())

refs:
    ItemRef: ListItemRef<Item, self.items, Int>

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
