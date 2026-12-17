
props:
    flag: AtomicBool = newAtomicBool()

acquire():
    self.flag.swap_until(True, False, current)

release():
    let is_held = self.flag.is_held(current)
    ensures(is_held)
    self.flag.store_notify(False, current)

is_held() -> Bool:
    let held = self.flag.is_held(current)
    RETURN held
