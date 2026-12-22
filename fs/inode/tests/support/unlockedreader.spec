import "../../inode.spec"

props:
    offset: Int = newInt()
    size: Int = newInt()

entry():
    global.inode.read(self.offset, self.size)
