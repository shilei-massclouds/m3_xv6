
props:
    flag: AtomicBool = newAtomicBool()

acquire():
    LABEL: L_Again
    let old = self.flag.swap(True)
    IF old == True:
        SUSPEND BusyCheck, L_Again

release():
    self.flag.store(False)
    RESUME BusyCheck
