import "../inode/inode.spec"

props:
    inode: Inode = newInode()
    offset: Int = newIntAtLeast(0)

write(bytes: String) -> Int:
    IF bytes.len == 0:
        RETURN 0

    self.inode.lock.acquire()
    let offset = self.offset
    let ret = self.inode.write(bytes, offset)
    IF ret < 0:
        self.inode.lock.release()
        RETURN ret

    self.offset = offset + ret
    self.inode.lock.release()

    RETURN ret

read(size: Int) -> String:
    self.inode.lock.acquire()
    let offset = self.offset
    let ret = self.inode.read(offset, size)
    self.offset = offset + ret.len
    self.inode.lock.release()
    RETURN ret

size() -> Int:
    let value = self.inode.size()
    RETURN value

seek(offset: Int) -> Int:
    IF offset < 0:
        RETURN -1
    self.offset = offset
    RETURN offset

tell() -> Int:
    RETURN self.offset
