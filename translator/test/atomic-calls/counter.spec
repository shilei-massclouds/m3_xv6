props:
    value: Int = newInt()

increment() -> Int:
    let before = self.value
    let updated = before + 1
    self.value = updated
    IF updated == 0:
        RETURN 0
    RETURN updated

observe() -> Int:
    RETURN self.value
