globals:
    counter: Counter = newCounter()
    worker0: Worker = newWorker()
    worker1: Worker = newWorker()
    worker2: Worker = newWorker()

main():
    START global.worker0, global.worker1
    JOIN global.worker0, global.worker1
    ensures(global.counter.value == 2)
