import "../../inode.spec"

locals:
    msg: String = newString()
    offset: Int = newInt()

entry():
    global.inode.write(local.msg, local.offset)
