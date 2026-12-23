props:
    value: Int = newIntInRange(0, 1)
    lock: SpinLock = newSpinLock()
    other: AtomicBool = newAtomicBool()

increment():
    self.lock.acquire()
    let previous = self.value
    self.value = previous + 1
    self.lock.release()

repeat():
    let previous = self.value
    self.value = previous + 1

outer() -> Int:
    let saved = 7
    self.repeat()
    self.repeat()
    RETURN saved

spin():
    self.spin()

wait_other():
    LABEL: L_Again
    let old = self.other.swap(True)
    IF old == True:
        SUSPEND BusyCheck, L_Again

store_plain():
    self.lock.flag.store(False)
