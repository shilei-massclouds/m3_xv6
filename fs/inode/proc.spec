
props:
    msg: String = newString()
    offset: Int = newInt()
    ret: Int = newInt()

entry():
    global.inode.lock.acquire()
    self.ret = global.inode.write(self.msg, self.offset)
    global.inode.lock.release()
