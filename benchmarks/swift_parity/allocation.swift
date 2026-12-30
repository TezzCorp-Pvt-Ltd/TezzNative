let blocks = UnsafeMutablePointer<UnsafeMutablePointer<Int>>.allocate(capacity: 4096)
defer { blocks.deallocate() }
for i in 0..<4096 {
    let data = UnsafeMutablePointer<Int>.allocate(capacity: 16)
    for k in 0..<16 {
        data[k] = i &* 11 &+ k
    }
    blocks[i] = data
}
var total = 1
for i in (0..<4096).reversed() {
    let data = blocks[i]
    for k in 0..<16 {
        total = (total &* 3 &+ data[k]) & 1_073_741_823
    }
    data.deallocate()
}
print(total)
