props:
    ftype: Int = 0
    refcnt: Int = 0
    readable: Bool = False
    writable: Bool = False
    off: Int = 0
    ip: InodeRef = NullRef

setup(inode_ref: InodeRef):
    self.ip = inode_ref
