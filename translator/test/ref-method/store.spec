import "item.spec"

props:
    items: [Item] = newList(2, newItem())

refs:
    ItemRef: ListItemRef<Item, self.items, Int>

at(i: Int) -> ItemRef:
    RETURN self.items[i]

len() -> Int:
    RETURN self.items.len
