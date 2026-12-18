main():
    let proc0 = newProcWriter()
    let proc1 = newProcWriter()

    let old_offset = global.file.tell()
    global.file.seek(0)
    let old_size = global.file.size()
    let old_content = global.file.read(old_size)
    global.file.seek(old_offset)
    let msg0 = proc0.msg
    let msg1 = proc1.msg

    START proc0, proc1
    JOIN proc0, proc1

    let new_offset = global.file.tell()
    global.file.seek(0)
    let new_size = global.file.size()
    let new_content = global.file.read(new_size)

    ensures(
        new_offset == old_offset + msg0.len + msg1.len &&
        new_content[new_offset:] == old_content[new_offset:] &&
        (
            new_content[old_offset:new_offset] == msg0 ++ msg1 ||
            new_content[old_offset:new_offset] == msg1 ++ msg0
        )
    )

    ensures_when(
        msg0.len > 0 || msg1.len > 0,
        new_content[0:old_offset] ==
            old_content[0:old_offset] ++ repeatByte(0, old_offset - old_content.len)
    )

    ensures_when(
        msg0.len == 0 && msg1.len == 0,
        new_content[0:old_offset] == old_content[0:old_offset]
    )
