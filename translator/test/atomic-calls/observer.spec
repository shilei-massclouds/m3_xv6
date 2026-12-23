locals:
    ret: Int = newInt()

entry():
    let result = global.counter.observe()
    current.ret = result
