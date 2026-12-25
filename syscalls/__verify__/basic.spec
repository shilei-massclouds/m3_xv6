main():
    let worker = newProcWorker()
    worker.trap_frame.a0.setString(newString())
    worker.trap_frame.a1.setInt(newInt())

    START worker
    JOIN worker

    let fd = worker.fd

    ensures_when(fd >= 0, fd < global.file_table.len && global.file_table.table[fd] /= NullRef)
