import "../../drivers/block/disk.spec"
import "../buffer/buffer.spec"

props:
    buffer: Buffer = newBuffer()
    disk: Disk = newDisk()
    lock: SpinLock = newSpinLock()

bread(blockno: Int) -> (Int, Block):
    let hit = self.bget(blockno)
    IF hit == False:
        let (ret, block) = self.disk.rw(blockno, False)
        IF ret /= 0:
            RETURN (ret, newBlock())
        self.buffer.bytes = block
        self.buffer.valid = True
        RETURN (0, block)
    ELSE:
        let data = self.buffer.bytes
        RETURN (0, data)

bget(blockno: Int) -> Bool:
    self.lock.acquire()

    let valid = self.buffer.valid
    let cached = self.buffer.blockno
    IF valid == True && cached == blockno:
        let refcnt = self.buffer.refcnt
        self.buffer.refcnt = refcnt + 1
        self.lock.release()
        RETURN True

    self.buffer.blockno = blockno
    self.buffer.refcnt = 1
    self.buffer.valid = False
    self.lock.release()
    RETURN False
