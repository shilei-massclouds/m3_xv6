import "../../drivers/block/block.spec"

props:
    valid: Bool = False
    blockno: Int = 0
    bytes: Block = newBlock()
    refcnt: Int = 0
