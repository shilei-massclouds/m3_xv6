atomic:
    IntToken.*
    StringToken.*
    AtomicBool.*

globals:
    file: File = newFile()
    proc0: Proc = newProc()
    proc1: Proc = newProc()

main():
    let old_content = global.file.content
    let old_offset = global.file.offset
    let msg0 = global.proc0.msg
    let msg1 = global.proc1.msg

    START global.proc0, global.proc1
    JOIN global.proc0, global.proc1

    let new_content = global.file.content
    let new_offset = global.file.offset

    ensures(
        new_offset == old_offset + msg0.len + msg1.len &&
        new_content[0:old_offset] == old_content[0:old_offset] &&
        new_content[new_offset:] == old_content[new_offset:] &&
        (
            new_content[old_offset:new_offset] == msg0 ++ msg1 ||
            new_content[old_offset:new_offset] == msg1 ++ msg0
        )
    )
