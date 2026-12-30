protocol RowSource {
    associatedtype Key: FixedWidthInteger
    func key(_ index: Int) -> Key
}

struct Rows: RowSource {
    let seed: Int
    func key(_ index: Int) -> Int { (seed &+ index &* 31) & 1048575 }
}

struct Frame {
    let first: Int
    let top: Int
    let height: Int
}

func layout<T: RowSource>(_ source: T, _ frame: Frame, _ checksum: Int) -> Int where T.Key == Int {
    let y = { (row: Int) in frame.top &+ row &* frame.height }
    var total = checksum
    for row in 0..<32 {
        let key = source.key(frame.first &+ row)
        total = (total &* 33 &+ key &+ y(row)) & 1073741823
    }
    return total
}

let source = Rows(seed: 17)
var total = 1
for i in 0..<20000 {
    let frame = Frame(first: (i &* 137) % 999969, top: -(i % 24), height: 24)
    total = layout(source, frame, total)
}
print(total)
