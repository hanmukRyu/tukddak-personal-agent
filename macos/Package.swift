// swift-tools-version: 5.9
import Foundation
import PackageDescription

// 묶지 않은 실행 파일(`swift run TukddakMac --headless`)도 앱과 같은 번들 번호와 권한 안내 글을 갖게 Info.plist 를 실행 파일에 넣는다.
let packageRoot = URL(fileURLWithPath: #filePath).deletingLastPathComponent().path

let package = Package(
    name: "TukddakMac",
    platforms: [.macOS(.v14)],
    products: [
        .library(name: "TukddakMacCore", targets: ["TukddakMacCore"]),
        .executable(name: "TukddakMac", targets: ["TukddakMac"]),
    ],
    targets: [
        .target(name: "TukddakMacCore", path: "Sources/TukddakMacCore"),
        .executableTarget(
            name: "TukddakMac",
            dependencies: ["TukddakMacCore"],
            path: "Sources/TukddakMac",
            linkerSettings: [
                .unsafeFlags([
                    "-Xlinker", "-sectcreate", "-Xlinker", "__TEXT", "-Xlinker", "__info_plist",
                    "-Xlinker", "\(packageRoot)/Resources/Info.plist",
                ]),
            ]
        ),
        .testTarget(name: "TukddakMacCoreTests", dependencies: ["TukddakMacCore"], path: "Tests/TukddakMacCoreTests"),
    ]
)
