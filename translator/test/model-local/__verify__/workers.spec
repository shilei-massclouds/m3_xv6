main():
    let worker = newWorker()
    let before = worker.port.value
    let flag = global.kernel.flag
    START worker
    JOIN worker
    let after = worker.port.value
    let result = worker.result
    ensures(after == before + 1)
    ensures(result == before + before + flag + 7)
