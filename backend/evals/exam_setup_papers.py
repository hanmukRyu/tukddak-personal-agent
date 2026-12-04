"""지어낸 영어 시험지를 PDF 와 쪽별 사진으로 만든다(기능 확인용. 실제 학교 시험이 아니다).

기출 한 부로 하는 학교 세팅의 화면 확인(evals/exam_setup_check.py)이 --exam-dir 로 받는 폴더를 만든다.
  hanbit2_final      한빛고 2학년 16문항      hanbit3_final_big  한빛고 3학년 22문항(같은 유형이 여러 번 나온다)
  hanbit2_mid_small  한빛고 2학년 11문항      hanbit1_final      한빛고 1학년 12문항
  noschool           학교 이름 칸이 비어 있다  tiny               6문항(분석하기에 모자란다)

    .venv/bin/python -m evals.exam_setup_papers <만들 폴더>
"""
import sys, pathlib
from playwright.sync_api import sync_playwright

P = {
 1: "Many people think that creativity is a gift that only a few are born with. However, studies of artists and inventors show that new ideas usually come from steady habits rather than sudden inspiration. They keep notebooks, set aside time every day, and return to the same problem again and again. Over months, small attempts add up to something original. In this sense, creativity is less like lightning and more like farming: it rewards those who prepare the ground and show up each morning.",
 2: "When a city plants trees along its streets, the benefits go far beyond appearance. Trees lower the temperature of sidewalks in summer, which reduces the need for air conditioning in nearby buildings. Their roots absorb rainwater and reduce flooding after storms. People who live on green streets also report walking more and feeling less stressed. For these reasons, some city planners now treat trees not as decoration but as a kind of public equipment, as necessary as street lights or drains.",
 3: "The Brookfield Library opened in 1924 with only two thousand books donated by local families. In 1958 a fire destroyed the east wing, but volunteers rebuilt it within a year. The library added a children's room in 1975 and began lending musical instruments in 2010. Today it holds more than ninety thousand items and is open every day except Monday. Visitors can borrow up to ten items at a time, and membership is free for anyone who lives in the county.",
 4: "Sleep is not simply a time when the brain shuts down. While we sleep, the brain ① <u>sorts</u> through the events of the day and decides which memories to keep. Students who sleep well after studying ② <u>remembers</u> more than those who stay up late. Researchers believe that the connections between brain cells ③ <u>are strengthened</u> during deep sleep. This is why reviewing notes just before bed can be ④ <u>surprisingly</u> effective. Cutting sleep to gain study time, ⑤ <u>which</u> many students do before exams, often produces the opposite result.",
 5: "In the nineteenth century, sailors who spent months at sea often became ill from a lack of vitamin C. A doctor named James Lind ① <u>noticed</u> that sailors who ate lemons recovered quickly. He divided sick sailors into groups and gave ② <u>each</u> group a different food. The group ③ <u>given</u> citrus fruit improved within a week. Although his experiment was simple, it showed ④ <u>what</u> careful comparison could reveal the cause of a disease. It took many years, however, before ships began ⑤ <u>carrying</u> fruit on every long voyage.",
 6: "A good map does not show everything. If a map included every tree and fence, it would be too ① <u>crowded</u> to read. Mapmakers must therefore decide what to leave out, and these choices depend on the map's ② <u>purpose</u>. A subway map, for example, ignores real distances so that the order of stations becomes ③ <u>clear</u>. A hiking map, on the other hand, shows small changes in height because they are ④ <u>useless</u> to walkers. In this way, every map is a ⑤ <u>simplified</u> picture made for a particular user.",
 7: "When we watch a skilled chef, it is easy to believe that talent explains everything. Yet most chefs describe their early years as a long series of burned sauces and ruined bread. What separated them from others was not that they failed less but that they _____. Each mistake became a note about heat, timing, or salt. A kitchen, they say, teaches patience before it teaches cooking.",
 8: "Languages change because their speakers change. Young people shorten words, borrow expressions from songs and games, and give old words new meanings. Older speakers often complain that the language is being damaged, but the same complaint was made about their own speech when they were young. A language that stopped changing would not be pure; it would simply be _____. The only languages that never change are the ones that nobody speaks.",
 9: "Scientists once believed that plants were passive, simply waiting for sun and rain. Recent research suggests a different picture. When insects begin eating the leaves of some plants, the plants release chemicals into the air, and nearby plants respond by producing bitter substances in their own leaves. In other words, plants _____. They cannot run away, so they have developed a quiet system of alarm.",
 10: ("The first bicycles had no pedals. Riders pushed themselves forward with their feet on the ground.",
      "(A) This design was fast but dangerous, because a rider sat high above the ground and could easily fall forward.",
      "(B) Decades later, inventors attached pedals directly to a very large front wheel, which allowed greater speed.",
      "(C) The problem was finally solved by the chain, which let two wheels of equal size be driven from the back, and the modern bicycle was born."),
 11: ("Honey is one of the few foods that almost never spoils.",
      "(A) Bees also add an enzyme that produces a small amount of a substance harmful to bacteria.",
      "(B) The main reason is that it contains very little water, so bacteria cannot grow in it.",
      "(C) Thanks to these two features, jars of honey found in ancient tombs were still safe to eat after thousands of years."),
 12: "Most people assume that multitasking saves time. ( ① ) When we switch from one task to another, however, the brain needs a moment to adjust. ( ② ) These moments are short, but they add up over a day. ( ③ ) In one study, workers who were interrupted by messages took longer to finish a report and made more errors. ( ④ ) Their work was faster and more accurate, even though they answered messages later. ( ⑤ ) Doing one thing at a time may feel slow, but it is often the quicker path.",
 13: "In an experiment, children were shown a box of toys and told they could play with any of them except one robot. Half of the children were warned gently, and the other half were warned in a strict voice. Six weeks later, the children were left alone with the same toys. Most of those who had received the strict warning played with the robot, while most of those who had been warned gently still avoided it. The gentle warning had led the children to believe that they themselves did not want the robot.",
 14: "A promise made in public is harder to break than one made in private. When people announce a goal to their friends, they feel that their reputation depends on reaching it. For this reason, some coaches ask athletes to share their training plans with the whole team.",
 15: "Reading a story aloud to young children does more than entertain them. It introduces words that rarely appear in everyday talk and shows how sentences fit together. Children who are read to every day begin school knowing thousands more words than those who are not.",
 16: "Volunteers at the animal shelter walks the dogs twice a day and clean the cages every morning. The work is tiring, but most of them says that the animals give back more than they take. Last year the shelter found new homes for over three hundred pets.",
 17: "Coral reefs cover less than one percent of the ocean floor, yet they ① <u>support</u> about a quarter of all sea life. Each reef is built by tiny animals ② <u>that</u> produce a hard skeleton over many years. When the water becomes too warm, the corals lose the algae ③ <u>living</u> inside them and turn white. A reef that stays white for too long ④ <u>die</u>, and the fish that depend on it disappear. Protecting reefs is therefore ⑤ <u>essential</u> for the people who rely on the sea for food.",
 18: "Before printing was invented, every book had to ① <u>be copied</u> by hand. A single copy could take a monk more than a year ② <u>to finish</u>. Because books were so rare, most people never learned ③ <u>how</u> to read. The printing press changed this situation ④ <u>complete</u> within a few decades. Books became cheap enough for ordinary families, ⑤ <u>whose</u> children could now study at home.",
 19: "Walking is one of the simplest ways ① <u>to improve</u> health. People who walk thirty minutes a day ② <u>have</u> a lower risk of heart disease than those who do not. Walking also helps the mind; many writers say their best ideas come ③ <u>while</u> they are on foot. The only equipment ④ <u>needing</u> is a comfortable pair of shoes. For this reason, doctors often recommend walking to patients ⑤ <u>who</u> find other exercise too difficult.",
 20: "People often believe that a larger choice makes shoppers happier. In one study, however, a store offered either six or twenty-four kinds of jam for tasting. More shoppers stopped at the large display, but far fewer of them actually bought a jar. Faced with too many options, they worried about choosing the wrong one and left with nothing. The study suggests that __________________.",
 21: "A river does not simply carry water to the sea. As it flows, it picks up soil from the mountains and drops it on the plains below. Over thousands of years this soil builds wide, flat fields that are ideal for farming. It is no accident that the earliest cities grew beside great rivers. In other words, rivers __________________.",
 22: "Children who grow up speaking two languages were once thought to be confused by them. Later research found the opposite. Because they constantly choose which language to use, these children practice controlling their attention many times a day. As a result, they are often better at ignoring distractions than children who speak one language. Using two languages, it seems, __________________.",
}
C = "①②③④⑤"
def ch(items): return '<ol class="ch">' + ''.join(f'<li>{C[i]} {t}</li>' for i, t in enumerate(items)) + '</ol>'
def q(n, inst, body, tail='', pts='3.3'): return f'<div class="q"><p class="inst"><b>{n}.</b> {inst} [{pts}점]</p><div class="box">{body}</div>{tail}</div>'
def order(n):
    a = P[n]; return f'<p>{a[0]}</p>' + ''.join(f'<p>{x}</p>' for x in a[1:])
MC = [
 q(1, "다음 글의 주제로 가장 적절한 것은?", P[1], ch(["the role of daily habits in creative work", "reasons why artists keep their ideas secret", "differences between inventors and farmers", "how inspiration changes with age", "ways to measure creativity in schools"]), '3.1'),
 q(2, "다음 글의 제목으로 가장 적절한 것은?", P[2], ch(["Why Old Trees Need Protection", "Street Trees: A City's Hidden Equipment", "The High Cost of Planting Trees", "How Air Conditioning Changed Cities", "Walking as the Best Exercise"]), '3.1'),
 q(3, "Brookfield Library에 관한 다음 글의 내용과 일치하지 <u>않는</u> 것은?", P[3], ch(["1924년에 문을 열었다.", "화재로 동쪽 건물이 소실된 적이 있다.", "2010년부터 악기를 대여하기 시작했다.", "월요일에도 문을 연다.", "한 번에 10점까지 빌릴 수 있다."]), '3.1'),
 q(4, "다음 글의 밑줄 친 부분 중, 어법상 <u>틀린</u> 것은?", P[4], '', '3.5'),
 q(5, "다음 글의 밑줄 친 부분 중, 어법상 <u>틀린</u> 것은?", P[5], '', '3.5'),
 q(6, "다음 글의 밑줄 친 부분 중, 문맥상 낱말의 쓰임이 적절하지 <u>않은</u> 것은?", P[6], '', '3.3'),
 q(7, "다음 빈칸에 들어갈 말로 가장 적절한 것은?", P[7], ch(["avoided difficult dishes", "kept careful track of what went wrong", "learned from famous teachers", "worked in expensive restaurants", "cooked only for their families"]), '3.6'),
 q(8, "다음 빈칸에 들어갈 말로 가장 적절한 것은?", P[8], ch(["dead", "simple", "popular", "foreign", "formal"]), '3.6'),
 q(9, "다음 빈칸에 들어갈 말로 가장 적절한 것은?", P[9], ch(["grow faster when they are alone", "depend on insects to spread seeds", "warn their neighbors of danger", "store water for dry seasons", "compete with each other for light"]), '3.8'),
 q(10, "주어진 글 다음에 이어질 글의 순서로 가장 적절한 것은?", order(10), ch(["(A) - (C) - (B)", "(B) - (A) - (C)", "(B) - (C) - (A)", "(C) - (A) - (B)", "(C) - (B) - (A)"]), '3.5'),
 q(11, "주어진 글 다음에 이어질 글의 순서로 가장 적절한 것은?", order(11), ch(["(A) - (C) - (B)", "(B) - (A) - (C)", "(B) - (C) - (A)", "(C) - (A) - (B)", "(C) - (B) - (A)"]), '3.5'),
 q(12, "글의 흐름으로 보아, 주어진 문장이 들어가기에 가장 적절한 곳은?", '<p class="given">Another group was allowed to finish the report before checking their messages.</p><p>' + P[12] + '</p>', '', '3.7'),
 q(13, "다음 글의 내용을 한 문장으로 요약하고자 한다. 빈칸 (A), (B)에 들어갈 말로 가장 적절한 것은?", P[13] + '<p class="sum">→ Children who were warned (A)_____ were more likely to follow the rule later, because they came to see the rule as their (B)_____ choice.</p>',
   ch(["(A) mildly … (B) own", "(A) mildly … (B) parents'", "(A) strictly … (B) own", "(A) strictly … (B) teacher's", "(A) repeatedly … (B) friends'"]), '4.0'),
 q(14, "다음 글의 밑줄 친 부분 중, 어법상 <u>틀린</u> 것은?", P[17], '', '3.5'),
 q(15, "다음 글의 밑줄 친 부분 중, 어법상 <u>틀린</u> 것은?", P[18], '', '3.5'),
 q(16, "다음 글의 밑줄 친 부분 중, 어법상 <u>틀린</u> 것은?", P[19], '', '3.6'),
 q(17, "다음 빈칸에 들어갈 말로 가장 적절한 것은?", P[20], ch(["more choices can lead to fewer decisions", "shoppers prefer sweet food to healthy food", "small stores sell better products", "tasting food makes people hungry", "prices matter more than variety"]), '3.8'),
 q(18, "다음 빈칸에 들어갈 말로 가장 적절한 것은?", P[21], ch(["are dangerous places to live near", "prepared the ground for human civilization", "change their course every few years", "carry less water than they once did", "separate one country from another"]), '3.8'),
 q(19, "다음 빈칸에 들어갈 말로 가장 적절한 것은?", P[22], ch(["slows down learning at school", "makes children forget their first language", "trains the brain to focus", "is useful only for travel", "requires expensive lessons"]), '3.9'),

]
OE = [
 q('서답형 1', "다음 글을 읽고, 밑줄 친 우리말과 같은 뜻이 되도록 〈보기〉의 단어를 모두 사용하여 문장을 완성하시오. (단어의 형태를 바꾸지 말 것)", P[14] + '<p><u>말로 한 약속은 지키기가 더 쉬워진다.</u></p><p class="given">〈보기〉 easier / spoken / becomes / a / keep / to / promise</p>', '', '5.0'),
 q('서답형 2', "다음 글을 읽고, 밑줄 친 우리말과 같은 뜻이 되도록 〈보기〉의 단어를 모두 사용하여 문장을 완성하시오. (단어의 형태를 바꾸지 말 것)", P[15] + '<p><u>아이들은 이야기를 들으면서 새로운 낱말을 배운다.</u></p><p class="given">〈보기〉 stories / children / while / new / learn / listening / words / to</p>', '', '5.0'),
 q('서답형 3', "다음 글에서 어법상 <u>틀린</u> 부분을 두 군데 찾아 바르게 고쳐 쓰시오.", P[16], '<p class="ans">(1) ______ → ______ &nbsp; (2) ______ → ______</p>', '6.0'),
]
CSS = """@page{size:A4;margin:14mm 13mm}body{font-family:'Apple SD Gothic Neo','Noto Sans KR',sans-serif;font-size:10.4pt;line-height:1.5;color:#111}
header{border:1.5px solid #111;padding:8px 12px;margin-bottom:10px}header h1{font-size:15pt;margin:0 0 4px;text-align:center}header table{width:100%;font-size:9.6pt;border-collapse:collapse}
header td{border:1px solid #111;padding:3px 6px}.note{font-size:9pt;margin:4px 0 0}.q{break-inside:avoid;margin:0 0 13px}.inst{margin:0 0 4px}.box{border:1px solid #777;padding:6px 9px;font-family:'Times New Roman',serif;font-size:11pt}
.box p{margin:0 0 4px}.given{border:1px dashed #555;padding:3px 6px}.sum{margin-top:6px!important}.ch{list-style:none;margin:5px 0 0;padding:0;font-family:'Times New Roman','Apple SD Gothic Neo',serif;font-size:10.8pt}.ch li{margin:1px 0}
h2{font-size:11pt;border-bottom:1px solid #111;margin:14px 0 8px;padding-bottom:2px}.foot{text-align:center;font-size:9pt;margin-top:10px}.fake{font-size:8pt;color:#666;text-align:right}"""
def html(school, grade, exam, sel, oe):
    n = len(sel) + len(oe)
    return f"""<!doctype html><html lang=ko><meta charset=utf-8><style>{CSS}</style><body>
<header><h1>{exam} 영어 문제지</h1><table><tr><td>{school}</td><td>{grade}학년</td><td>과목: 영어</td><td>선택형 {len(sel)}문항 · 서답형 {len(oe)}문항 (총 {n}문항)</td></tr></table>
<p class="note">※ 선택형은 OMR 카드에, 서답형은 답안지에 작성하시오.</p></header><p class="fake">기능 확인용으로 지어낸 시험지</p>
<h2>선택형</h2>{''.join(sel)}{'<h2>서답형</h2>' + ''.join(oe) if oe else ''}<p class="foot">- 끝 - 수고하셨습니다.</p></body></html>"""
out = pathlib.Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
docs = {
 "hanbit2_final": html("한빛고등학교", 2, "2026학년도 1학기 기말고사", MC[:13], OE),
 "hanbit3_final_big": html("한빛고등학교", 3, "2026학년도 1학기 기말고사", MC, OE),
 "noschool": html("", 2, "2026학년도 1학기 기말고사", MC[:13], OE).replace("<td></td>", "<td>( &nbsp; &nbsp; )고등학교</td>"),
 "hanbit1_final": html("한빛고등학교", 1, "2026학년도 1학기 기말고사", MC[:10], OE[:2]),
 "hanbit2_mid_small": html("한빛고등학교", 2, "2026학년도 1학기 중간고사", [MC[0], MC[2], MC[3], MC[5], MC[6], MC[9], MC[11], MC[12]], OE[::2] + [OE[1]]),
 "tiny": html("한빛고등학교", 2, "2026학년도 1학기 중간고사", MC[:5], OE[:1]),
}
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page()
    for name, doc in docs.items():
        pg.set_content(doc); pg.pdf(path=str(out / f"{name}.pdf"), format="A4", print_background=True)
    b.close()
import pypdfium2 as pdfium
for name in docs:
    pdf = pdfium.PdfDocument(str(out / f"{name}.pdf"))
    print(name, len(pdf), "쪽")
    for i in range(len(pdf)):
        pdf[i].render(scale=2.0).to_pil().convert("RGB").save(out / f"{name}_p{i+1}.jpg", quality=88)
