import Foundation

/// 메모 앱이 주는 본문(HTML)을 글로 바꾼다. 그림과 첨부는 읽지 않는다.
public enum NotesHTML {
    /// 서버의 `materials.MAX_TEXT` 와 같다.
    public static let maxCharacters = 24_000

    public struct Text: Equatable {
        public let text: String
        public let truncated: Bool
    }

    private static let blockTags: Set<String> = [
        "div", "p", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "li", "tr", "table", "blockquote", "pre", "section", "article", "header", "footer",
    ]
    private static let skippedTags: Set<String> = ["style", "script", "head", "title", "object"]

    private static let entities: [String: String] = [
        "amp": "&", "lt": "<", "gt": ">", "quot": "\"", "apos": "'", "nbsp": "\u{00A0}", "middot": "·", "hellip": "…",
        "ndash": "–", "mdash": "—", "lsquo": "‘", "rsquo": "’", "ldquo": "“", "rdquo": "”", "bull": "•", "copy": "©",
        "times": "×", "divide": "÷", "deg": "°", "rarr": "→", "larr": "←",
    ]

    public static func text(from html: String, limit: Int = maxCharacters) -> Text {
        let full = plainText(html)
        if full.count > limit {
            return Text(text: String(full.prefix(limit)), truncated: true)
        }
        return Text(text: full, truncated: false)
    }

    public static func plainText(_ html: String) -> String {
        var out = ""
        var skipDepth = 0
        var skipping: String?
        let chars = Array(html)
        var i = 0

        func newline() {
            if !out.isEmpty, !out.hasSuffix("\n") { out.append("\n") }
        }

        while i < chars.count {
            let ch = chars[i]
            if ch == "<" {
                // 주석
                if i + 3 < chars.count, chars[i + 1] == "!", chars[i + 2] == "-", chars[i + 3] == "-" {
                    var j = i + 4
                    while j + 2 < chars.count, !(chars[j] == "-" && chars[j + 1] == "-" && chars[j + 2] == ">") { j += 1 }
                    i = min(j + 3, chars.count)
                    continue
                }
                guard let close = closingBracket(chars, from: i + 1) else {
                    // 닫히지 않은 `<` 는 글자로 둔다
                    if skipDepth == 0 { out.append(ch) }
                    i += 1
                    continue
                }
                let inner = String(chars[(i + 1)..<close])
                i = close + 1
                let isClosing = inner.hasPrefix("/")
                let name = tagName(inner)
                guard !name.isEmpty else { continue }
                if skippedTags.contains(name) {
                    if isClosing {
                        if skipping == name {
                            skipDepth -= 1
                            if skipDepth <= 0 { skipDepth = 0; skipping = nil }
                        }
                    } else if !inner.hasSuffix("/") {
                        if skipping == nil { skipping = name; skipDepth = 1 } else if skipping == name { skipDepth += 1 }
                    }
                    continue
                }
                if skipDepth > 0 { continue }
                if name == "br" {
                    out.append("\n")
                } else if name == "li" {
                    newline()
                    if !isClosing { out.append("- ") }
                } else if name == "td" || name == "th" {
                    if isClosing { out.append("\t") }
                } else if name == "hr" {
                    newline()
                } else if blockTags.contains(name) {
                    newline()
                }
                continue
            }
            if skipDepth > 0 {
                i += 1
                continue
            }
            if ch == "&", let (decoded, next) = entity(chars, from: i) {
                out.append(decoded)
                i = next
                continue
            }
            if ch == " " || ch == "\n" || ch == "\r" || ch == "\t" {
                // HTML 안의 줄바꿈과 이어진 빈칸은 빈칸 하나다. 줄 앞의 빈칸은 버린다.
                if let last = out.last, last != "\n", last != " " { out.append(" ") }
            } else {
                out.append(ch)
            }
            i += 1
        }
        return tidy(out)
    }

    private static func closingBracket(_ chars: [Character], from start: Int) -> Int? {
        var quote: Character?
        var j = start
        // 꼬리표는 글자·`/`·`!` 로 시작한다. 아니면 그냥 `<` 글자다("a < b").
        guard j < chars.count, chars[j].isLetter || chars[j] == "/" || chars[j] == "!" || chars[j] == "?" else { return nil }
        while j < chars.count {
            let c = chars[j]
            if let q = quote {
                if c == q { quote = nil }
            } else if c == "\"" || c == "'" {
                quote = c
            } else if c == ">" {
                return j
            }
            j += 1
        }
        return nil
    }

    private static func tagName(_ inner: String) -> String {
        var s = Substring(inner)
        if s.hasPrefix("/") { s = s.dropFirst() }
        return String(s.prefix { $0.isLetter || $0.isNumber }).lowercased()
    }

    private static func entity(_ chars: [Character], from start: Int) -> (String, Int)? {
        var j = start + 1
        var body = ""
        while j < chars.count, j - start <= 10, chars[j] != ";" {
            guard chars[j].isLetter || chars[j].isNumber || chars[j] == "#" else { return nil }
            body.append(chars[j])
            j += 1
        }
        guard j < chars.count, chars[j] == ";", !body.isEmpty else { return nil }
        if body.hasPrefix("#") {
            let digits = body.dropFirst()
            let code: UInt32?
            if digits.hasPrefix("x") || digits.hasPrefix("X") {
                code = UInt32(digits.dropFirst(), radix: 16)
            } else {
                code = UInt32(digits)
            }
            guard let code, let scalar = Unicode.Scalar(code) else { return nil }
            return (String(Character(scalar)), j + 1)
        }
        guard let decoded = entities[body] ?? entities[body.lowercased()] else { return nil }
        return (decoded, j + 1)
    }

    /// 줄 끝의 빈칸을 떼고, 빈 줄이 셋 넘게 이어지지 않게 한다.
    private static func tidy(_ s: String) -> String {
        var lines: [String] = []
        var blank = 0
        for raw in s.split(separator: "\n", omittingEmptySubsequences: false) {
            var line = raw.replacingOccurrences(of: "\u{00A0}", with: " ")
            while line.hasSuffix(" ") || line.hasSuffix("\t") { line.removeLast() }
            if line.trimmingCharacters(in: .whitespaces).isEmpty {
                blank += 1
                if blank <= 1 { lines.append("") }
            } else {
                blank = 0
                lines.append(line)
            }
        }
        return lines.joined(separator: "\n").trimmingCharacters(in: .whitespacesAndNewlines)
    }

    /// 찾기 결과에 붙이는 앞부분 몇 줄. 첫 줄이 제목과 같으면 뺀다.
    public static func snippet(from plain: String, title: String, maxLines: Int = 3, maxCharacters: Int = 200) -> String {
        var lines = plain.split(whereSeparator: \.isNewline).map { $0.trimmingCharacters(in: .whitespaces) }.filter { !$0.isEmpty }
        if let first = lines.first, FolderScope.fold(first) == FolderScope.fold(title.trimmingCharacters(in: .whitespaces)) {
            lines.removeFirst()
        }
        let joined = lines.prefix(maxLines).joined(separator: "\n")
        return joined.count > maxCharacters ? String(joined.prefix(maxCharacters)) + "…" : joined
    }
}
