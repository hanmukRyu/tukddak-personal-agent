import XCTest
@testable import TukddakMacCore

final class FolderScopeTests: XCTestCase {
    var tree: TempTree!
    var scope: FolderScope!

    override func setUp() {
        tree = TempTree()
        tree.file("Docs/a.txt", "가")
        tree.file("Docs/시험지/3과 본문.pdf", "본문")
        tree.file("Docs/.env", "SECRET")
        tree.file("Docs/.ssh/id", "SECRET")
        tree.file("Docs/Thing.app/Contents/info.txt", "꾸러미 안")
        tree.file("Outside/secret.txt", "밖")
        tree.symlink("Docs/out-dir", to: tree.path("Outside"))
        tree.symlink("Docs/out-file.txt", to: tree.path("Outside/secret.txt"))
        tree.symlink("Docs/in-dir", to: tree.path("Docs/시험지"))
        tree.symlink("Docs/hidden-link", to: tree.path("Docs/.ssh"))
        tree.symlink("Docs/dangling", to: tree.path("Docs/없는 것"))
        scope = FolderScope(paths: [tree.path("Docs")], labeler: { _ in "문서" })
    }

    private func assertNotAllowed(_ path: String, file: StaticString = #filePath, line: UInt = #line) {
        XCTAssertThrowsError(try scope.resolve(path), file: file, line: line) { error in
            guard case ScopeError.notAllowed = error else {
                return XCTFail("not_allowed 여야 하는데 \(error)", file: file, line: line)
            }
        }
    }

    func testResolvesFileInsideAllowedFolder() throws {
        let r = try scope.resolve("문서/시험지/3과 본문.pdf")
        XCTAssertEqual(r.realPath, tree.path("Docs/시험지/3과 본문.pdf"))
        XCTAssertFalse(r.isDirectory)
        XCTAssertEqual(r.folder.label, "문서")
        XCTAssertTrue(try scope.resolve("문서/시험지").isDirectory)
        XCTAssertTrue(try scope.resolve("문서").isDirectory)
    }

    func testDotDotIsRejectedWithoutTouchingDisk() {
        assertNotAllowed("문서/../Outside/secret.txt")
        assertNotAllowed("문서/시험지/../../Outside/secret.txt")
        // 풀면 안으로 돌아오는 경로도 받지 않는다
        assertNotAllowed("문서/시험지/../a.txt")
        assertNotAllowed("문서/./a.txt")
    }

    func testSymlinkLeavingTheFolderIsRejected() {
        assertNotAllowed("문서/out-dir/secret.txt")
        assertNotAllowed("문서/out-file.txt")
        assertNotAllowed("문서/out-dir")
    }

    func testSymlinkStayingInsideIsAllowed() throws {
        let r = try scope.resolve("문서/in-dir/3과 본문.pdf")
        XCTAssertEqual(r.realPath, tree.path("Docs/시험지/3과 본문.pdf"))
    }

    func testHiddenFilesAndFoldersAreRejected() {
        assertNotAllowed("문서/.env")
        assertNotAllowed("문서/.ssh/id")
        // 보이는 이름의 링크로 숨긴 폴더에 들어가는 것도 막는다
        assertNotAllowed("문서/hidden-link/id")
    }

    func testFinderHiddenFlagIsRejected() throws {
        let p = tree.file("Docs/flagged.txt")
        var url = URL(fileURLWithPath: p)
        var values = URLResourceValues()
        values.isHidden = true
        try url.setResourceValues(values)
        assertNotAllowed("문서/flagged.txt")
    }

    func testPackageContentsAreRejected() {
        assertNotAllowed("문서/Thing.app/Contents/info.txt")
        assertNotAllowed("문서/Thing.app")
    }

    func testUnknownFolderAndEmptyPath() {
        assertNotAllowed("다운로드/a.txt")
        assertNotAllowed("")
        assertNotAllowed("/")
        // 절대 경로는 첫 토막이 허락한 폴더 이름이 아니라서 거절된다
        assertNotAllowed(tree.path("Docs/a.txt"))
        assertNotAllowed("/etc/passwd")
    }

    func testMissingFileIsNotFound() {
        for path in ["문서/없는 파일.txt", "문서/dangling"] {
            XCTAssertThrowsError(try scope.resolve(path)) { error in
                guard case ScopeError.notFound = error else { return XCTFail("not_found 여야 하는데 \(error)") }
            }
        }
    }

    func testNoFoldersMeansNothingIsAllowed() {
        scope = FolderScope(paths: [], labeler: { _ in "문서" })
        assertNotAllowed("문서/a.txt")
    }

    func testLabelMatchingIgnoresUnicodeFormAndCase() throws {
        scope = FolderScope(paths: [tree.path("Docs")], labeler: { _ in "문서".decomposedStringWithCanonicalMapping })
        XCTAssertEqual(scope.labels, ["문서"])
        XCTAssertNoThrow(try scope.resolve("문서/a.txt"))
        XCTAssertNoThrow(try scope.resolve("문서".decomposedStringWithCanonicalMapping + "/a.txt"))
        // 모델이 풀어 쓴 자모(NFD)로 돌려줘도 같은 파일이다
        XCTAssertNoThrow(try scope.resolve("문서/시험지/" + "3과 본문.pdf".decomposedStringWithCanonicalMapping))
    }

    func testDuplicateLabelsGetNumbers() {
        tree.dir("Other/Docs")
        scope = FolderScope(paths: [tree.path("Docs"), tree.path("Other/Docs"), tree.path("Docs"), tree.path("없는 폴더"), "relative"],
                            labeler: { _ in "문서" })
        XCTAssertEqual(scope.labels, ["문서", "문서 2"])
    }

    func testAllowedFolderGivenAsSymlinkIsResolved() throws {
        tree.symlink("DocsLink", to: tree.path("Docs"))
        scope = FolderScope(paths: [tree.path("DocsLink")], labeler: { _ in "문서" })
        XCTAssertEqual(scope.folders.first?.realPath, tree.path("Docs"))
        XCTAssertNoThrow(try scope.resolve("문서/a.txt"))
    }

    func testContractPath() {
        XCTAssertEqual(scope.contractPath(forRealPath: tree.path("Docs/시험지/3과 본문.pdf")), "문서/시험지/3과 본문.pdf")
        XCTAssertNil(scope.contractPath(forRealPath: tree.path("Outside/secret.txt")))
        XCTAssertNil(scope.contractPath(forRealPath: tree.path("Docs/.env")))
        XCTAssertNil(scope.contractPath(forRealPath: tree.path("Docs/Thing.app/Contents/info.txt")))
        // 이름이 비슷한 옆 폴더는 안이 아니다
        tree.file("Docs2/b.txt")
        XCTAssertNil(scope.contractPath(forRealPath: tree.path("Docs2/b.txt")))
    }
}
