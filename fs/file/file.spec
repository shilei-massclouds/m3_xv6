
props:
    content: String = newString()
    offset: Int = newIntInRange(0, content.len + 1)
    lock: SpinLock = newSpinLock()

write(bytes: String) -> Int:
    IF bytes.len == 0:
        RETURN 0

    self.lock.acquire()
    let content = self.content
    let offset = self.offset
    let new_offset = offset + bytes.len
    self.content = content[0:offset] ++ bytes ++ content[new_offset:]
    self.offset = new_offset
    self.lock.release()

    RETURN bytes.len

read(size: Int) -> String:
    self.lock.acquire()
    let offset = self.offset
    let end = offset + size
    let ret = self.content[offset:end]
    self.offset = offset + ret.len
    self.lock.release()
    RETURN ret

size() -> Int:
    RETURN self.content.len

seek(offset: Int):
    self.offset = offset

tell() -> Int:
    RETURN self.offset
