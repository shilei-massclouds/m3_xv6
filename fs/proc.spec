
props:
    msg: String = empString()

entry():
    global.file.write(self.msg)
