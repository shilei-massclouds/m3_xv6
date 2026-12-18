props:
    ret: Int = newInt()

entry():
    let result = global.counter.observe()
    self.ret = result
