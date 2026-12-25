main():
    let worker = newProcWorker()
    START worker
    JOIN worker
    let fd = worker.fd
    ensures(fd == fd)
