props:
    value: Int = newInt()
    vals: [Int] = newList(2, 0)

read_value() -> Int:
    let v = self.value
    RETURN v

bump(delta: Int) -> Int:
    let previous = self.value
    self.value = previous + delta
    RETURN previous

read_global() -> Int:
    let flag = global.flag
    RETURN flag
