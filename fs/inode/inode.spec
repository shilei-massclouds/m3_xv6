
props:
    content: String = newString()
    lock: SpinLock = newSpinLock()

write(bytes: String, offset: Int) -> Int:
    IF bytes.len == 0:
        RETURN 0

    IF offset < 0:
        RETURN -1

    self.lock.acquire()

    let content = self.content
    IF offset > content.len:
        self.lock.release()
        RETURN -1

    let new_offset = offset + bytes.len
    self.content = content[0:offset] ++ bytes ++ content[new_offset:]
    let new_content = self.content

    self.lock.release()

    ensures(
        new_content == content[0:offset] ++ bytes ++ content[new_offset:]
    )

    RETURN bytes.len

size() -> Int:
    RETURN self.content.len

read(offset: Int, size: Int) -> String:
    let ret = self.content[offset: (offset + size)]
    RETURN ret
