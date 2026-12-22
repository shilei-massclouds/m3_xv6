
locals:
    msg: String = newString()
    offset: Int = newInt()
    ret: Int = newInt()

entry():
    global.inode.lock.acquire()
    local.ret = global.inode.write(local.msg, local.offset)
    global.inode.lock.release()
