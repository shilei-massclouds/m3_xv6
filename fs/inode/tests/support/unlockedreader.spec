import "../../inode.spec"

locals:
    offset: Int = newInt()
    size: Int = newInt()

entry():
    global.inode.read(current.offset, current.size)
