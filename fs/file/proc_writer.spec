
locals:
    msg: String = newString()

entry():
    global.file.write(current.msg)
