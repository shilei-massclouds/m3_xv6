import "../../drivers/block/block.spec"

locals:
    index: Int = newInt()
    bytes: Block = newBlock()

entry():
    let ref = global.bcache.bread(current.index)
    current.bytes = ref.bytes
