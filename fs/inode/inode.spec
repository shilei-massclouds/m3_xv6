
props:
    content: String = newString()

write(bytes: String, offset: Int) -> Int:
    IF bytes.len == 0:
        RETURN 0

    IF offset < 0:
        RETURN -1

    let content = self.content

    IF offset > content.len:
        RETURN -1

    let new_offset = offset + bytes.len
    self.content = content[0:offset] ++ bytes ++ content[new_offset:]

    let new_content = self.content

    ensures(
        new_content == content[0:offset] ++ bytes ++ content[new_offset:]
    )

    RETURN bytes.len
