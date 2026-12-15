
props:
    msg: String = newString()

entry():
    global.file.write(self.msg)
