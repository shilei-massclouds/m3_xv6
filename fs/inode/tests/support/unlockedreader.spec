import "../../inode.spec"

locals:
    offset: Int = newInt()
    size: Int = newInt()

entry():
    global.inode.read(local.offset, local.size)
