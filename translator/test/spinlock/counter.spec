props:
    value: Int = newIntInRange(0, 1)
    lock: SpinLock = newSpinLock()
    other: AtomicBool = newAtomicBool()

increment():
    self.lock.acquire()
    let previous = self.value
    self.value = previous + 1
    self.lock.release()

repeat(again: Bool):
    IF again == True:
        NEXTHOP repeat(False)
    let previous = self.value
    self.value = previous + 1

outer() -> Int:
    let saved = 7
    self.repeat(True)
    RETURN saved

spin():
    NEXTHOP spin()

wait_other():
    self.other.swap_until(True, False, current)

store_plain():
    self.lock.flag.store(False)
