import "../buffer/block.spec"

locals:
    index: Int = newInt()
    ret: Int = newInt()
    bytes: Block = newBlock()

entry():
    let (ret, bytes) = global.bcache.bread(current.index)
    current.ret = ret
    current.bytes = bytes
