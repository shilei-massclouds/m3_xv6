
locals:
    offset: Int = newIntAtLeast(0)
    size: Int = newIntAtLeast(0)
    ret: String = newString()

entry():
    global.inode.lock.acquire()
    local.ret = global.inode.read(local.offset, local.size)
    global.inode.lock.release()
