
props:
    offset: Int = newIntAtLeast(0)
    size: Int = newIntAtLeast(0)
    ret: String = newString()

entry():
    global.inode.lock.acquire()
    self.ret = global.inode.read(self.offset, self.size)
    global.inode.lock.release()
