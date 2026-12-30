let src = UnsafeMutablePointer<Int>.allocate(capacity: 512)
let dst = UnsafeMutablePointer<Int>.allocate(capacity: 512)
defer { dst.deallocate(); src.deallocate() }
for i in 0..<512 {
    src[i] = i &* 19
}
var total = 1
for block in 0..<4096 {
    src[(block &* 7) & 511] = total
    UnsafeMutableRawPointer(dst).copyMemory(from: src, byteCount: 4096)
    for j in 0..<512 {
        total = (total &* 13 &+ dst[j]) & 1_073_741_823
    }
}
print(total)
