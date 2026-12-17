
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
    IF offset <= content.len:
        let new_offset = offset + bytes.len
        self.content = content[0:offset] ++ bytes ++ content[new_offset:]
        let new_content = self.content
        let ret = bytes.len
    ELSE:
        let ret = -1

    self.lock.release()

    ensures(
        ret == -1 ||
        new_content == content[0:offset] ++ bytes ++ content[new_offset:]
    )

    RETURN ret
