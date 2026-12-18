main():
    let worker = newWorker()
    let observer = newObserver()
    let observer_id = observer.id
    let before = global.counter.value
    START worker, observer
    JOIN worker, observer
    ensures(global.counter.value == before + 1)
    ensures(observer.id == observer_id)
    ensures(observer.ret == before || observer.ret == before + 1)
