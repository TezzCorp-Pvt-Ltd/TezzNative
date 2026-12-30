typealias Block = UnsafeMutablePointer<UInt8>
let slots = UnsafeMutablePointer<Block>.allocate(capacity: 257)
let sizes = UnsafeMutablePointer<Int>.allocate(capacity: 257)
defer {
    sizes.deallocate()
    slots.deallocate()
}
var value = 1
for round in 0..<256 {
    for i in 0..<257 {
        let n = 2 + (round &* 59 &+ i &* 787) % 3500
        let p = Block.allocate(capacity: n)
        p[0] = UInt8(i % 113)
        p[n - 1] = UInt8(round % 113)
        slots[i] = p
        sizes[i] = n
    }
    for j in 0..<257 {
        let i = (j &* 61 &+ round) % 257
        let p = slots[i]
        let n = sizes[i]
        value = (value &* 33 &+ n &+ Int(p[0]) &* 11 &+ Int(p[n - 1])) & 1_073_741_823
        p.deallocate()
    }
}
print(value)
