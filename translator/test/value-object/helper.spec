props:
    value: Int = newInt()

bump(delta: Int) -> Int:
    let v = self.value
    let result = v + delta
    RETURN result

read_global() -> Int:
    let f = global.flag
    RETURN f
