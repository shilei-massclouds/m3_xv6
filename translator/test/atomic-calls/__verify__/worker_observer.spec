main():
    let worker = newWorker()
    let observer = newObserver()
    let observer_id = observer.id
    let before = global.counter.value
    START worker, observer
    JOIN worker, observer
    assert(global.counter.value == before + 1)
    assert(observer.id == observer_id)
    assert(observer.ret == before || observer.ret == before + 1)
