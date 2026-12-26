import "item.spec"

props:
    items: [Item] = newList(2, newItem())

refs:
    ItemRef: ListItemRef<Item, self.items, Int>
