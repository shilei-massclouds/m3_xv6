main():
    let proc0 = newProcReader()
    let proc1 = newProcReader()

    let index0 = proc0.index
    let index1 = proc1.index

    START proc0, proc1
    JOIN proc0, proc1

    let bytes0 = proc0.bytes
    let bytes1 = proc1.bytes

    ensures(
        index0 != index1 ||
        bytes0 == bytes1
    )
