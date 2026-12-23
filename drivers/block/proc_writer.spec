locals:
    sector_no: Int = newInt()
    bytes: String = newStringOfLength(512)

entry():
    global.disk.lock.acquire()
    global.disk.write(current.sector_no, current.bytes)
    global.disk.lock.release()
