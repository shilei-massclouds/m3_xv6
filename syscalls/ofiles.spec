props:
    files: [FileRef] = newList(16, NullRef)

list-like:
    files

alloc(file_ref: FileRef) -> Int:
    let maybe = self.files.find(\f -> f == NullRef)
    IF Just(fd) == maybe:
        self.files[fd] = file_ref
        RETURN fd
    RETURN -1
