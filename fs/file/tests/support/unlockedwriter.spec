import "../../file.spec"

props:
    msg: String = newString()
    offset: Int = newIntAtLeast(0)

entry():
    global.file.inode.write(self.msg, self.offset)
