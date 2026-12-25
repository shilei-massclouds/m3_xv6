main():
    let file_ref = global.kernel.file_table.alloc()
    ensures(file_ref /= NullRef)

    let inode_ref = global.kernel.inode_table.iget(newInt())
    ensures(inode_ref /= NullRef)

    let ref = global.kernel.namei.go(newString())
    ensures(ref == NullRef || ref >= 0)
