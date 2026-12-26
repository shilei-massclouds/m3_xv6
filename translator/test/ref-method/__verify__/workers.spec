main():
    let worker = newWorker()
    START worker
    JOIN worker
    let result = worker.result
    ensures(result == 7)
