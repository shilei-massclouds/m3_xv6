locals:
    ret: Int = newInt()

entry():
    let result = global.counter.observe()
    local.ret = result
