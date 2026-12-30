main():
    let index = newInt()
    let data = newStringOfLength(512)
    let ret = global.disk.write(index, data)
    let (rret, read_back) = global.disk.read(index)

    if ret == 0 && rret == 0:
        assert(read_back == data)
