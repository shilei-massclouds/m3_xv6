main():
    let worker = newProcWorker()
    worker.trap_frame.a0.setString(newString())
    worker.trap_frame.a1.setInt(newInt())

    START worker
    JOIN worker

    let fd = worker.trap_frame.a0.toInt()
    if fd >= 0:
        assert(fd < worker.ofiles.len())
        let file_ref = worker.ofiles[fd]
        assert(file_ref /= NullRef)
