import "file_table.spec"
import "inode_table.spec"
import "dentry.spec"
import "namei.spec"

props:
    file_table: FileTable = newFileTable()
    inode_table: InodeTable = newInodeTable()
    root_dirents: [Dentry] = newList(4, [
        newDentry(newString(), 2),
        newDentry(newString(), 3),
        newDentry(newString(), 4),
        newDentry(newString(), 5)
    ])
    namei: NameI = newNameI()

refs:
    DentryRef: ListItemRef<Dentry, self.root_dirents, Int>
