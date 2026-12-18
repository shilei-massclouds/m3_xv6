atomic:
    IntToken.*
    Counter.{increment}

globals:
    counter: Counter = newCounter()

scenario:
    workers
    worker_observer
