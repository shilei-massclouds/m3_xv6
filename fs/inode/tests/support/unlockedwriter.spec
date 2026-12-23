import "../../inode.spec"

locals:
    msg: String = newString()
    offset: Int = newInt()

entry():
    global.inode.write(current.msg, current.offset)
