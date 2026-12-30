main():
    let index = newInt()
    let (ret, sector) = global.disk.read(index)

    if ret == 0:
        assert(sector.len == 512)
