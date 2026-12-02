// swift-tools-version: 5.9
import PackageDescription

let package = Package(
    name: "RTgCalls",
    products: [
        .library(name: "RTgCalls", targets: ["RTgCalls"]),
    ],
    targets: [
        .target(
            name: "CRTgCore",
            path: "Sources/CRTgCore",
            publicHeadersPath: "."
        ),
        .target(
            name: "RTgCalls",
            dependencies: ["CRTgCore"],
            path: "Sources/RTgCalls",
            linkerSettings: [
                .unsafeFlags(["-L../../native/build", "-lrtgcore"])
            ]
        ),
        .testTarget(
            name: "RTgCallsTests",
            dependencies: ["RTgCalls"],
            path: "Tests/RTgCallsTests"
        ),
    ]
)
