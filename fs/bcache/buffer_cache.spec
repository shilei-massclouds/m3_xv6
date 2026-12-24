import "../../drivers/block/disk.spec"
import "buffer.spec"

props:
    buffers: [Buffer] = newList(16, newBuffer())
    disk: Disk = newDisk()
    lock: SpinLock = newSpinLock()

refs:
    # Choice1:
    BufferRef: ListItemRef<Buffer, self.buffers, Int>
    # Choice2:
    BufferRef: Ref<Buffer>

bread(blockno: Int) -> BufferRef:
    let ref = self.bget(blockno)
    let valid = ref.valid
    IF valid == False:
        let (ret, block) = self.disk.rw(blockno, False)
        IF ret == 0:
            ref.bytes = block
            ref.valid = True

    RETURN ref

bget(blockno: Int) -> BufferRef:
    self.lock.acquire()

    let maybe_ref = self.buffers.find(\b -> b.blockno == blockno)
    IF Just(ref) == maybe_ref:
        let refcnt = ref.refcnt
        ref.refcnt = refcnt + 1
        self.lock.release()
        RETURN ref

    let empty_ref = self.buffers.find(\b -> b.refcnt == 0)
    IF Just(ref) == empty_ref:
        self.buffer.blockno = blockno
        self.buffer.refcnt = 1
        self.buffer.valid = False
        self.lock.release()
        RETURN ref

    ensures(False)
