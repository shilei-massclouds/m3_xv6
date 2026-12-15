props:
    contents: String = newString()

deliver(message: String) -> Int:
    let previous = self.contents
    self.contents = message
    let delivered = self.contents
    self.contents = previous ++ delivered
    RETURN delivered.len
