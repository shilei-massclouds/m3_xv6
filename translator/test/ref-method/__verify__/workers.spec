main():
    let worker = newWorker()
    START worker
    JOIN worker
    let result = worker.result
    assert(result == 7)

    let len = global.store.len()
    assert(len == 2)

    let ref = global.store.at(1)
    assert(ref /= NullRef)
