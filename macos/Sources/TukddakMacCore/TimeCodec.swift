import Foundation

/// 서버와 주고받는 시각. 시간대가 붙은 ISO 8601 이다.
public enum TimeCodec {
    public struct Parsed: Equatable {
        public let date: Date
        /// 글에 시간대(Z, +09:00)가 붙어 있었는지
        public let hadZone: Bool
    }

    private static let pattern = try! NSRegularExpression(
        pattern: #"^(\d{4})-(\d{2})-(\d{2})(?:[Tt ](\d{2}):(\d{2})(?::(\d{2})(?:[.,](\d{1,9}))?)?)?\s*([Zz]|[+-]\d{2}(?::?\d{2})?)?$"#)

    /// 시간대가 없으면 `defaultZone` 의 시각으로 읽는다. 날짜만 있으면 그날 0시다.
    public static func parseDetailed(_ text: String, defaultZone: TimeZone = .current) -> Parsed? {
        let s = text.trimmingCharacters(in: .whitespacesAndNewlines)
        let range = NSRange(s.startIndex..<s.endIndex, in: s)
        guard let m = pattern.firstMatch(in: s, range: range) else { return nil }
        func group(_ i: Int) -> String? {
            guard let r = Range(m.range(at: i), in: s) else { return nil }
            return String(s[r])
        }
        guard let year = group(1).flatMap({ Int($0) }), let month = group(2).flatMap({ Int($0) }),
              let day = group(3).flatMap({ Int($0) }) else { return nil }
        let hour = group(4).flatMap { Int($0) } ?? 0
        let minute = group(5).flatMap { Int($0) } ?? 0
        let second = group(6).flatMap { Int($0) } ?? 0
        guard (1...12).contains(month), (1...31).contains(day), (0...24).contains(hour),
              (0...59).contains(minute), (0...60).contains(second) else { return nil }
        var nanos = 0
        if let f = group(7) {
            nanos = Int(f.padding(toLength: 9, withPad: "0", startingAt: 0)) ?? 0
        }
        var zone = defaultZone
        var hadZone = false
        if let z = group(8) {
            hadZone = true
            if z == "Z" || z == "z" {
                zone = TimeZone(secondsFromGMT: 0)!
            } else {
                let sign = z.hasPrefix("-") ? -1 : 1
                let digits = z.dropFirst().replacingOccurrences(of: ":", with: "")
                let hh = Int(digits.prefix(2)) ?? 0
                let mm = digits.count >= 4 ? (Int(digits.dropFirst(2).prefix(2)) ?? 0) : 0
                guard hh <= 23, mm <= 59, let tz = TimeZone(secondsFromGMT: sign * (hh * 3600 + mm * 60)) else { return nil }
                zone = tz
            }
        }
        var cal = Calendar(identifier: .gregorian)
        cal.timeZone = zone
        var comps = DateComponents()
        comps.year = year
        comps.month = month
        comps.day = day
        comps.hour = hour
        comps.minute = minute
        comps.second = second
        comps.nanosecond = nanos
        guard let date = cal.date(from: comps) else { return nil }
        // 2월 31일처럼 없는 날짜는 달력이 다음 달로 넘긴다. 그런 것은 받지 않는다.
        let back = cal.dateComponents([.year, .month, .day], from: date)
        if hour < 24, back.year != year || back.month != month || back.day != day { return nil }
        return Parsed(date: date, hadZone: hadZone)
    }

    public static func parse(_ text: String, defaultZone: TimeZone = .current) -> Date? {
        parseDetailed(text, defaultZone: defaultZone)?.date
    }

    /// 시간대가 붙은 글만 받는다(시킬 일의 만든 때·끝나는 때).
    public static func parseStrict(_ text: String) -> Date? {
        guard let p = parseDetailed(text), p.hadZone else { return nil }
        return p.date
    }

    /// `2026-12-11T15:00:00+09:00` 꼴. 그 맥의 시간대로 적는다.
    public static func format(_ date: Date, timeZone: TimeZone = .current) -> String {
        let f = DateFormatter()
        f.calendar = Calendar(identifier: .gregorian)
        f.locale = Locale(identifier: "en_US_POSIX")
        f.timeZone = timeZone
        f.dateFormat = "yyyy-MM-dd'T'HH:mm:ssXXXXX"
        return f.string(from: date)
    }
}
