main():
    let worker = newWorker()
    START worker
    JOIN worker
    let result = worker.result
    ensures(result == 7)

    let len = global.store.len()
    ensures(len == 2)

    let ref = global.store.at(1)
    ensures(ref /= NullRef)
