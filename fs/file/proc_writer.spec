
locals:
    msg: String = newString()

entry():
    global.file.write(local.msg)
