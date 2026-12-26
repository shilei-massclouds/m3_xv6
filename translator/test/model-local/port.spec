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

set_first(v: Int) -> Int:
    let maybe = self.vals.find(\x -> x == 0)
    IF Just(idx) == maybe:
        self.vals[idx] = v
        let read_back = self.vals[idx]
        RETURN read_back
    RETURN -1
