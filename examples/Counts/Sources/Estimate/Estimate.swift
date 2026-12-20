/// Each prompt costs three passes. The batch has a single shared preview.
public func cost(for prompts: Int) -> Int {
    precondition((1...20).contains(prompts))
    return 3 * prompts + 1
}
