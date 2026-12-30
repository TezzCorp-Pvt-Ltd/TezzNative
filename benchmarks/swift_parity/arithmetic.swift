var state = 17
for i in 0..<4_000_000 {
    state = ((state &* 33) ^ (i &* 31 &+ 7)) & 1_073_741_823
}
print(state)
