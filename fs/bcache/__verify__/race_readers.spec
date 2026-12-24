main():
    let proc0 = newProcReader()
    let proc1 = newProcReader()

    let index0 = proc0.index
    let index1 = proc1.index

    START proc0, proc1
    JOIN proc0, proc1

    let ret0 = proc0.ret
    let ret1 = proc1.ret
    let bytes0 = proc0.bytes
    let bytes1 = proc1.bytes

    ensures(
        index0 != index1 ||
        ret0 != 0 ||
        ret1 != 0 ||
        bytes0 == bytes1
    )
