import XCTest
@testable import TukddakMacCore

final class FileServiceTests: XCTestCase {
    var tree: TempTree!
    var service: FileService!
    let t0 = Date(timeIntervalSince1970: 1_780_000_000)

    struct FakeIndex: ContentSearching {
        var hits: [String]
        func paths(containing words: [String], under roots: [String], limit: Int) -> [String]? { hits }
    }

    override func setUp() {
        tree = TempTree()
        tree.file("Docs/3과 본문.pdf", "pdf", modified: t0.addingTimeInterval(300))
        tree.file("Docs/시험지/3과_본문_변형.hwpx", "hwpx", modified: t0.addingTimeInterval(200))
        tree.file("Docs/시험지/4과 본문.pdf", "pdf", modified: t0.addingTimeInterval(100))
        tree.file("Docs/notes.txt", "오늘의 시험 범위는 3과부터 5과까지", modified: t0)
        tree.file("Docs/.hidden.txt", "3과 숨김")
        tree.file("Docs/.git/3과 config", "숨긴 폴더")
        tree.file("Docs/Thing.app/Contents/3과 안.txt", "꾸러미")
        tree.file("Outside/3과 밖.txt", "밖")
        tree.symlink("Docs/3과 링크.txt", to: tree.path("Outside/3과 밖.txt"))
        tree.symlink("Docs/밖 폴더", to: tree.path("Outside"))
        service = FileService(scope: FolderScope(paths: [tree.path("Docs")], labeler: { _ in "문서" }), contentSearch: nil)
    }

    private func search(_ query: String? = nil, folder: String? = nil, content: Bool = false, limit: Int = 20) throws -> FileService.SearchResult {
        try service.search(OpArgs.FilesSearch(query: query, folder: folder, content: content, limit: limit))
    }

    func testSearchByNamePart() throws {
        let r = try search("3과")
        XCTAssertEqual(r.files.map(\.path), ["문서/3과 본문.pdf", "문서/시험지/3과_본문_변형.hwpx"])
        XCTAssertFalse(r.truncated)
        XCTAssertEqual(r.files[0].name, "3과 본문.pdf")
        XCTAssertEqual(r.files[0].size, 3)
        XCTAssertEqual(r.files[0].modified, t0.addingTimeInterval(300))
    }

    func testWordsAreMatchedSeparatelyAndCaseInsensitively() throws {
        XCTAssertEqual(try search("3과 본문").files.count, 2)
        XCTAssertEqual(try search("본문 PDF").files.map(\.name), ["3과 본문.pdf", "4과 본문.pdf"])
        XCTAssertEqual(try search("없는말").files, [])
    }

    func testNoQueryGivesMostRecentlyModifiedFirst() throws {
        let r = try search()
        XCTAssertEqual(r.files.map(\.name), ["3과 본문.pdf", "3과_본문_변형.hwpx", "4과 본문.pdf", "notes.txt"])
    }

    func testHiddenPackageAndSymlinkedFilesAreNeverListed() throws {
        let names = try search().files.map(\.name) + (try search("3과").files.map(\.name))
        for bad in [".hidden.txt", "3과 config", "3과 안.txt", "3과 밖.txt", "3과 링크.txt"] {
            XCTAssertFalse(names.contains(bad), bad)
        }
    }

    func testLimitAndTruncated() throws {
        let r = try search(limit: 2)
        XCTAssertEqual(r.files.count, 2)
        XCTAssertTrue(r.truncated)
        XCTAssertEqual(try search(limit: 999).files.count, 4)
    }

    func testFolderArgumentNarrowsTheSearch() throws {
        XCTAssertEqual(try search(folder: "문서/시험지").files.map(\.name), ["3과_본문_변형.hwpx", "4과 본문.pdf"])
        XCTAssertThrowsError(try search(folder: "문서/../Outside")) { XCTAssertEqual(($0 as? DeviceError)?.code, .notAllowed) }
        XCTAssertThrowsError(try search(folder: "문서/밖 폴더")) { XCTAssertEqual(($0 as? DeviceError)?.code, .notAllowed) }
        XCTAssertThrowsError(try search(folder: "문서/없는 폴더")) { XCTAssertEqual(($0 as? DeviceError)?.code, .notFound) }
        XCTAssertThrowsError(try search(folder: "문서/notes.txt")) { XCTAssertEqual(($0 as? DeviceError)?.code, .notFound) }
    }

    func testContentSearchFallsBackToReadingTextFiles() throws {
        // 임시 폴더는 Spotlight 가 색인하지 않는다. 색인이 없을 때의 대신 길(글 파일 직접 읽기)로 찾는다.
        XCTAssertEqual(try search("시험 범위").files, [])
        XCTAssertEqual(try search("시험 범위", content: true).files.map(\.path), ["문서/notes.txt"])
    }

    func testContentHitsOutsideTheScopeAreDropped() throws {
        service.contentSearch = FakeIndex(hits: [
            tree.path("Outside/3과 밖.txt"), tree.path("Docs/.hidden.txt"), tree.path("Docs/Thing.app/Contents/3과 안.txt"),
            tree.path("Docs/3과 링크.txt"), "/etc/passwd", tree.path("Docs/없는 파일"), tree.path("Docs/notes.txt"),
        ])
        let r = try search("범위", content: true)
        XCTAssertEqual(r.files.map(\.path), ["문서/notes.txt"])
    }

    func testNameHitsComeBeforeContentHits() throws {
        service.contentSearch = FakeIndex(hits: [tree.path("Docs/notes.txt"), tree.path("Docs/3과 본문.pdf")])
        XCTAssertEqual(try search("3과", content: true).files.map(\.name), ["3과 본문.pdf", "3과_본문_변형.hwpx", "notes.txt"])
    }

    func testSpotlightQueryEscapesQuotesAndWildcards() {
        XCTAssertEqual(SpotlightContentSearch.queryString(words: ["a\"b", "c*d\\e"]),
                       #"kMDItemTextContent == "*a\"b*"cd && kMDItemTextContent == "*c\*d\\e*"cd"#)
    }

    func testSpotlightFindsIndexedContent() throws {
        // 기본은 이 테스트 파일이 든 폴더에서 이 낱말을 찾는다: tukddakspotlightprobe7391
        // 그 폴더가 색인되지 않는 곳이면(점으로 시작하는 폴더 아래 등) 건너뛴다. 다른 폴더로 해 보려면:
        //   TUKDDAK_SPOTLIGHT_DIR=/색인된/폴더 TUKDDAK_SPOTLIGHT_WORD=낱말 swift test --filter testSpotlightFindsIndexedContent
        let env = ProcessInfo.processInfo.environment
        let dir = env["TUKDDAK_SPOTLIGHT_DIR"] ?? (#filePath as NSString).deletingLastPathComponent
        let word = env["TUKDDAK_SPOTLIGHT_WORD"] ?? "tukddakspotlightprobe7391"
        let hits = SpotlightContentSearch().paths(containing: [FolderScope.fold(word)], under: [dir], limit: 10)
        guard let hits, !hits.isEmpty else {
            throw XCTSkip("이 폴더는 Spotlight 가 색인하지 않았어요: \(dir)")
        }
        XCTAssertTrue(hits.allSatisfy { $0.hasPrefix(dir) }, "찾는 범위 밖의 파일이 나왔다")
        if env["TUKDDAK_SPOTLIGHT_DIR"] == nil {
            XCTAssertTrue(hits.contains { $0.hasSuffix("FileServiceTests.swift") })
        }
    }

    // MARK: 읽기

    func testReadReturnsBytesAndName() throws {
        let f = try service.read("문서/notes.txt")
        XCTAssertEqual(f.name, "notes.txt")
        XCTAssertEqual(String(decoding: f.data, as: UTF8.self), "오늘의 시험 범위는 3과부터 5과까지")
    }

    func testReadRefusesEverythingOutsideTheScope() {
        for path in ["문서/../Outside/3과 밖.txt", "문서/3과 링크.txt", "문서/밖 폴더/3과 밖.txt", "문서/.hidden.txt",
                     "문서/.git/3과 config", "문서/Thing.app/Contents/3과 안.txt", "다운로드/x", "/etc/passwd"] {
            XCTAssertThrowsError(try service.read(path), path) { XCTAssertEqual(($0 as? DeviceError)?.code, .notAllowed, path) }
        }
        XCTAssertThrowsError(try service.read("문서/없음.txt")) { XCTAssertEqual(($0 as? DeviceError)?.code, .notFound) }
        XCTAssertThrowsError(try service.read("문서/시험지")) { XCTAssertEqual(($0 as? DeviceError)?.code, .notFound) }
    }

    func testReadRefusesFilesOverTwelveMegabytes() throws {
        XCTAssertEqual(FileService.maxBytes, 12 * 1024 * 1024)
        let big = tree.file("Docs/big.bin", "")
        let exact = tree.file("Docs/exact.bin", "")
        XCTAssertEqual(truncate(big, off_t(FileService.maxBytes + 1)), 0)
        XCTAssertEqual(truncate(exact, off_t(FileService.maxBytes)), 0)
        XCTAssertThrowsError(try service.read("문서/big.bin")) { XCTAssertEqual(($0 as? DeviceError)?.code, .tooBig) }
        XCTAssertEqual(try service.read("문서/exact.bin").data.count, FileService.maxBytes)
    }

    func testReadDoesNotFollowASymlinkSwappedInAfterTheCheck() throws {
        // 확인을 지난 경로가 그사이 링크로 바뀌었을 때: 열 때 따라가지 않는다
        let p = tree.path("Docs/swap.txt")
        try FileManager.default.createSymbolicLink(atPath: p, withDestinationPath: tree.path("Outside/3과 밖.txt"))
        XCTAssertThrowsError(try FileService.readChecked(realPath: p, maxBytes: 100)) {
            XCTAssertEqual(($0 as? DeviceError)?.code, .notAllowed)
        }
    }
}
