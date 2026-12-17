atomic:
    IntToken.*
    StringToken.*
    AtomicBool.*

globals:
    inode: Inode = newInode()
    proc0: Proc = newProc()
    proc1: Proc = newProc()

main():
    let offset0 = global.proc0.offset
    let offset1 = global.proc1.offset
    let msg0 = global.proc0.msg
    let msg1 = global.proc1.msg
    let new_offset0 = offset0 + msg0.len
    let new_offset1 = offset1 + msg1.len

    START global.proc0, global.proc1
    JOIN global.proc0, global.proc1

    let new_content = global.inode.content

    ensures(
        new_content[offset0:new_offset0] == msg0 ||
        new_content[offset1:new_offset1] == msg1
    )
