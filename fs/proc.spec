
props:
    msg: String

entry():
    global.file.write(self.msg)
