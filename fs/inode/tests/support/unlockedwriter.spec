import "../../inode.spec"

props:
    msg: String = newString()
    offset: Int = newInt()

entry():
    global.inode.write(self.msg, self.offset)
