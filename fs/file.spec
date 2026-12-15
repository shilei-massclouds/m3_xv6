
props:
    content: String = newString()
    offset: Int = newIntInRange(0, content.len + 1)

write(bytes: String) -> Int:
    RETURN bytes.len

/*
write(bytes: String) -> Int:
    let content = self.content
    let offset = self.offset
    let bytes_len = bytes.len
    let new_offset = offset + bytes_len

    IF bytes_len == 0:
        RETURN 0

    self.content = content[0:offset] ++ bytes ++ content[new_offset:]
    self.offset = new_offset

    RETURN bytes_len
*/
