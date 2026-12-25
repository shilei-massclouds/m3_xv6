locals:
    result: Int = newInt()

entry():
    let h = newHelper(5)
    let v = h.bump(1)
    let f = h.read_global()
    current.result = v + f
