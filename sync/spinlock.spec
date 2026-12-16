
props:
    flag: AtomicBool = newAtomicBool()

acquire():
    let flag = self.flag.swap(True)
    IF flag == True:
        NEXTHOP acquire()

release():
    self.flag.store(False)
