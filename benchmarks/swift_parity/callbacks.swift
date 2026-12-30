func step(_ bias: Int, _ state: Int, _ row: Int) -> Int {
    ((state &* 17 &+ bias) ^ row) & 1_073_741_823
}

var total = 1
for group in 0..<8192 {
    let bias = group &* 3 &+ 5
    let apply = { (state: Int, row: Int) in step(bias, state, row) }
    for row in 0..<256 {
        total = apply(total, row)
    }
}
print(total)
