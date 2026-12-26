locals:
    result: Int = newInt()

entry():
    let maybe = global.store.items.find(\i -> i.value == 0)
    IF Just(ref) == maybe:
        ref.set_value(7)
        let v = ref.get_value()
        current.result = v
