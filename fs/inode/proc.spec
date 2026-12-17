
props:
    msg: String = newString()
    offset: Int = newInt()
    ret: Int = newInt()

entry():
    self.ret = global.inode.write(self.msg, self.offset)
