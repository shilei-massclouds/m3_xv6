locals:
    ret: Int = newInt()

entry():
    global.counter.increment()
    global.counter.observe()
