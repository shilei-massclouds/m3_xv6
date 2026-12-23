main():
    let index = newInt()
    let (ret, sector) = global.disk.read(index)

    ensures_when(ret == 0, sector.len == 512)
