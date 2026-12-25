main():
    let worker = newWorker()
    let flag = global.kernel.flag
    START worker
    JOIN worker
    let result = worker.result
    ensures(result == 6 + flag)
