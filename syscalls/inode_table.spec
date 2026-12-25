import "../fs/inode/inode.spec"

props:
    inodes: [Inode] = newList(16, newInode())
    lock: SpinLock = newSpinLock()

refs:
    InodeRef: ListItemRef<Inode, self.inodes, Int>

iget(inum: Int) -> InodeRef:
    self.lock.acquire()
    let cached = self.inodes.find(\ip -> ip.refcnt > 0 && ip.inum == inum)
    IF Just(ref) == cached:
        let refcnt = ref.refcnt
        ref.refcnt = refcnt + 1
        self.lock.release()
        RETURN ref
    let free = self.inodes.find(\ip -> ip.refcnt == 0)
    IF Just(ref) == free:
        ref.inum = inum
        ref.refcnt = 1
        ref.valid = False
        self.lock.release()
        RETURN ref
    ensures(False)
