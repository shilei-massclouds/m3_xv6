atomic:
    IntToken.*
    StringToken.*
    AtomicBool.*

globals:
    cache: Cache = newCache()

main():
    let target = newInt()
    let marked = global.cache.inner.markAndRead(target, 7, 6, True)
    ensures(marked == True || marked == False)

    let ref = global.cache.inner.first()
    global.cache.inner.set(ref, 11, 4, True)
    let afterSet = global.cache.inner.valueOf(ref)
    let flag = global.cache.inner.flagOf(ref)
    let count = global.cache.inner.countOf(ref)
    ensures(afterSet == 11)
    ensures(flag == True)
    ensures(count == 4)

    let old = global.cache.inner.bump(ref, 5)
    let bumped = global.cache.inner.valueOf(ref)
    ensures(old == 11)
    ensures(bumped == 16)

    let copied = global.cache.inner.copy(ref)
    global.cache.inner.set(copied, 21, 4, True)
    let throughOriginal = global.cache.inner.valueOf(ref)
    ensures(throughOriginal == 21)

    let aliasedPrevious = global.cache.inner.aliasWrite(copied, 30)
    let throughRef = global.cache.inner.valueOf(ref)
    ensures(aliasedPrevious == 21)
    ensures(throughRef == 30)

    let (pairedValue, pairedRef) = global.cache.inner.pair(ref)
    let pairedRead = global.cache.inner.valueOf(pairedRef)
    ensures(pairedValue == 30)
    ensures(pairedRead == 30)

    global.cache.inner.set(pairedRef, 44, 5, False)
    let finalValue = global.cache.inner.valueOf(ref)
    let finalFlag = global.cache.inner.flagOf(ref)
    let finalCount = global.cache.inner.countOf(ref)
    ensures(finalValue == 44)
    ensures(finalFlag == False)
    ensures(finalCount == 5)

    let lookupTarget = global.cache.inner.valueOf(ref)
    let looked = global.cache.inner.lookup(lookupTarget)
    let lookedUp = global.cache.inner.valueOf(looked)
    ensures(lookedUp == lookupTarget)

    let seeded5 = global.cache.inner.seededFlag(5)
    let seeded9 = global.cache.inner.seededFlag(9)
    let seeded12 = global.cache.inner.seededFlag(12)
    let seeded99 = global.cache.inner.seededFlag(99)
    let seededCount = global.cache.inner.seededTrueCount()
    let initializedCount = global.cache.inner.initializedCount()
    let explicitCount = global.cache.inner.explicitCount()
    let literalCount = global.cache.inner.literalCount()
    ensures(seeded5 == True)
    ensures(seeded9 == False)
    ensures(seeded12 == True)
    ensures(seeded99 == False)
    ensures(seededCount == 5)
    ensures(initializedCount == 4)
    ensures(explicitCount == 6)
    ensures(literalCount == 10)

    let direct = global.cache.inner.lookup(newInt())
    let directValue = global.cache.inner.valueOf(direct)
    let directField = direct.value
    let directCount = direct.count
    let directFlag = direct.flag
    let directFieldCount = global.cache.inner.countOf(direct)
    let directFieldFlag = global.cache.inner.flagOf(direct)
    ensures(directField == directValue)
    ensures(directCount == directFieldCount)
    ensures(directFlag == directFieldFlag)

    let ranged = global.cache.inner.lookup(newIntInRange(0, 10))
    let rangedValue = global.cache.inner.valueOf(ranged)
    let rangedField = ranged.value
    ensures(rangedField == rangedValue)
