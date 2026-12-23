locals:
    msg: String = newString()
    offset: Int = newInt()
    size: Int = newInt()
    ret: Int = newInt()
    content: String = newString()

entry():
    global.inode.lock.acquire()
    current.ret = global.inode.write(current.msg, current.offset)
    global.inode.lock.release()
