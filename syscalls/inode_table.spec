import "../fs/inode/inode.spec"

props:
    inodes: [Inode] = newList(16, newInode())
    lock: SpinLock = newSpinLock()

refs:
    InodeRef: ListItemRef<Inode, self.inodes, Int>

lookup(inum: Int) -> InodeRef:
    self.lock.acquire()
    let maybe_ref = self.inodes.find(\ip -> ip.inum == inum)
    IF Just(ref) == maybe_ref:
        let refcnt = ref.refcnt
        ref.refcnt = refcnt + 1
        self.lock.release()
        RETURN ref
    self.lock.release()
    RETURN NullRef
