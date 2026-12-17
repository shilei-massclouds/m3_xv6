props:
    payload: String = newString()
    ret: Int = newInt()

entry():
    self.ret = global.mailbox.deliver(self.payload)
    self.ret = self.ret + 1
