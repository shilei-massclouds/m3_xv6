props:
    payload: String = newString()

entry():
    global.mailbox.deliver(self.payload)
