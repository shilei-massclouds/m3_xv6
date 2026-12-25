main():
    let file_ref = global.kernel.file_table.alloc()
    ensures(file_ref /= NullRef)

    let inode_ref = global.kernel.inode_table.iget(0)
    ensures(inode_ref /= NullRef)

    let name = newString()
    let ref = global.kernel.namei.go(name)
    ensures(ref == ref)
