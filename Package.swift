// swift-tools-version:5.9
import PackageDescription

let package = Package(
    name: "ADNovelFactory",
    platforms: [.macOS(.v14)],
    targets: [
        .executableTarget(
            name: "ADNovelFactory",
            path: "Sources/NovelFactory",
            resources: [
                .copy("../../Resources/AppIcon.icns"),
                .copy("../../Resources/Info.plist")
            ],
            linkerSettings: [
                .linkedFramework("Security")
            ]
        )
    ]
)
