main():
    let worker = newWorker()
    let before = worker.port.value
    let flag = global.kernel.flag
    START worker
    JOIN worker
    let after = worker.port.value
    let result = worker.result
    assert(after == before + 1)
    assert(result == before + before + flag + 7)
