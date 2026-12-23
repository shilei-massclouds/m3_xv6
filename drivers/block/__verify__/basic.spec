main():
    let sector0 = global.disk.read(0)
    ensures(sector0.len == 512)

    let sector7 = global.disk.read(7)
    ensures(sector7.len == 512)
