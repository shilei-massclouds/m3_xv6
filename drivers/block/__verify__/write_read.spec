main():
    let data = newStringOfLength(512)
    global.disk.write(3, data)
    let read_back = global.disk.read(3)
    ensures(read_back == data)
