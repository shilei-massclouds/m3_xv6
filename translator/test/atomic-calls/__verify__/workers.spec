main():
    let worker0 = newWorker()
    let worker1 = newWorker()
    let before = global.counter.value
    START worker0, worker1
    JOIN worker0, worker1
    ensures(global.counter.value == before + 2)
