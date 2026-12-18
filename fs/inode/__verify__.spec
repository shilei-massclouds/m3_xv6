atomic:
    IntToken.*
    StringToken.*
    AtomicBool.*

globals:
    inode: Inode = newInode()
    proc0: Proc = newProc()
    proc1: Proc = newProc()

main():
    let old_size = global.inode.size()
    global.inode.lock.acquire()
    let old_content = global.inode.read(0, old_size)
    global.inode.lock.release()
    let offset0 = global.proc0.offset
    let offset1 = global.proc1.offset
    let msg0 = global.proc0.msg
    let msg1 = global.proc1.msg
    let new_offset0 = offset0 + msg0.len
    let new_offset1 = offset1 + msg1.len

    START global.proc0, global.proc1
    JOIN global.proc0, global.proc1

    let ret0 = global.proc0.ret
    let ret1 = global.proc1.ret
    let new_size = global.inode.size()
    global.inode.lock.acquire()
    let new_content = global.inode.read(0, new_size)
    global.inode.lock.release()

    ensures_when(
        ret0 > 0 && ret1 > 0,
        new_content[offset0:new_offset0] == msg0 ||
        new_content[offset1:new_offset1] == msg1
    )

    ensures_when(ret0 > 0 && ret1 <= 0, new_content[offset0:new_offset0] == msg0)
    ensures_when(ret1 > 0 && ret0 <= 0, new_content[offset1:new_offset1] == msg1)

    ensures_when(ret0 <= 0 && ret1 <= 0, new_content == old_content)
