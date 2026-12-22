import "../../file.spec"

locals:
    msg: String = newString()
    offset: Int = newIntAtLeast(0)

entry():
    global.file.inode.write(local.msg, local.offset)
