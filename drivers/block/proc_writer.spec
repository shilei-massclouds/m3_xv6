locals:
    sector_no: Int = newInt()
    bytes: Sector = newSector()

entry():
    global.disk.lock.acquire()
    global.disk.write(current.sector_no, current.bytes)
    global.disk.lock.release()
