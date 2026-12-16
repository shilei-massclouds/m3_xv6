
props:
    flag: AtomicBool = newAtomicBool()

acquire():
    self.flag.swap_until(True, False, current)

release():
    self.flag.store_notify(False)
