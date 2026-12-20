// swift-tools-version: 6.0
import PackageDescription
let package = Package(
    name: "Estimate",
    platforms: [.macOS(.v14)],
    products: [.library(name: "Estimate", targets: ["Estimate"])],
    targets: [
        .target(name: "Estimate"),
        .testTarget(name: "EstimateTests", dependencies: ["Estimate"])
    ]
)
