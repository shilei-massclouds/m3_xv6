main():
    let writer = newProcWriter()
    let reader = newProcReader()

    let old_size = global.inode.size()
    global.inode.lock.acquire()
    let old_content = global.inode.read(0, old_size)
    global.inode.lock.release()
    let writer_offset = writer.offset
    let writer_msg = writer.msg
    let reader_offset = reader.offset
    let reader_size = reader.size

    START writer, reader
    JOIN writer, reader

    let writer_ret = writer.ret
    let reader_content = reader.content
    let new_size = global.inode.size()
    global.inode.lock.acquire()
    let new_content = global.inode.read(0, new_size)
    global.inode.lock.release()

    if writer_ret <= 0:
        assert(new_content == old_content)
    if writer_ret > 0:
        assert(new_content[writer_offset:(writer_offset + writer_msg.len)] == writer_msg)
    assert(
        reader_content == old_content[reader_offset:(reader_offset + reader_size)] ||
        reader_content == new_content[reader_offset:(reader_offset + reader_size)]
    )
