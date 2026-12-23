props:
    contents: String = newString()

replaceContents(message: String) -> Int:
    self.contents = message
    RETURN message.len

snapshot() -> String:
    RETURN self.contents

deliver(message: String) -> Int:
    let previous = global.mailbox.contents
    let seen = current.ret
    current.ret = seen + message.len
    IF message.len == 0:
        RETURN 0
    ELSE:
        global.mailbox.contents = message
        let delivered = self.contents
        IF delivered.len >= 1:
            self.contents = previous ++ delivered
        ELSE:
            self.contents = previous
    RETURN message.len
