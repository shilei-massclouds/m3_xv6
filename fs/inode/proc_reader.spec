locals:
    msg: String = newString()
    offset: Int = newInt()
    size: Int = newInt()
    ret: Int = newInt()
    content: String = newString()

entry():
    global.inode.lock.acquire()
    current.content = global.inode.read(current.offset, current.size)
    global.inode.lock.release()
