import "file.spec"

props:
    files: [File] = newList(16, newFile())
    lock: SpinLock = newSpinLock()

refs:
    FileRef: ListItemRef<File, self.files, Int>

alloc() -> FileRef:
    self.lock.acquire()
    let maybe_ref = self.files.find(\f -> f.ftype == 0)
    IF Just(ref) == maybe_ref:
        ref.ftype = 1
        ref.refcnt = 1
        self.lock.release()
        RETURN ref
    self.lock.release()
    RETURN NullRef
