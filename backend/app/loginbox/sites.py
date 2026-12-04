"""로그인을 맡길 수 있는 사이트. 비밀번호를 어느 주소의 어느 칸에 넣는지와, 로그인됐는지를 무엇으로 아는지를 적는다.

사이트를 더하려면 여기에 Site 하나를 더한다(네이버부터 시작한다). 값은 비밀이 아니다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import quote, urlparse

from ..config import settings


@dataclass(frozen=True)
class Site:
    key: str
    name: str
    domains: tuple[str, ...]          # 이 사이트로 치는 도메인. 주소의 호스트가 이것으로 끝나면 같은 사이트다. 로그인한 브라우저는 이 밖의 화면으로 가지 못한다
    login_url: str                    # 로그인 화면. {next} 자리에 로그인 뒤에 갈 주소가 들어간다
    login_hosts: tuple[str, ...]      # 비밀번호를 넣어도 되는 호스트(정확히 같아야 한다)
    login_path: str                   # 로그인 화면의 경로에 들어 있는 말(정규식). 읽으려던 페이지가 이리로 돌려보내지면 로그인이 풀린 것이다
    id_selector: str
    pw_selector: str
    cookies: tuple[str, ...]          # 로그인되면 생기는 쿠키 이름
    cookie_url: str
    home: str
    bad_login: str                    # 아이디나 비밀번호가 틀렸을 때 화면에 나오는 말(정규식)
    read_posts: tuple[str, ...] = ()  # 읽기만 하는데 POST 로 보내는 주소(정규식). 쓰기 관문이 이것은 막지 않는다(app/websession.py)

    def owns(self, url: str) -> bool:
        host = (urlparse(url).hostname or "").lower()
        return any(host == d or host.endswith("." + d) for d in self.domains)

    def is_login_page(self, url: str) -> bool:
        u = urlparse(url)
        return (u.hostname or "").lower() in self.login_hosts and bool(re.search(self.login_path, u.path))

    def login_address(self, next_url: str) -> str:
        return self.login_url.replace("{next}", quote(next_url if self.owns(next_url) else self.home, safe=""))


NAVER = Site(
    key="naver", name="네이버", domains=("naver.com",),
    login_url="https://nid.naver.com/nidlogin.login?mode=form&url={next}",
    login_hosts=("nid.naver.com",), login_path=r"nidlogin",
    id_selector="#id", pw_selector="#pw",
    cookies=("NID_AUT", "NID_SES"), cookie_url="https://www.naver.com", home="https://www.naver.com/",
    bad_login=r"(아이디|비밀번호).{0,30}(잘못 입력|확인해 주세요|일치하지)|가입하지 않은 아이디",
)

_SITES: dict[str, Site] = {NAVER.key: NAVER}


def register_site(s: Site) -> Site:
    """시험용 사이트를 더한다(로컬의 흉내 사이트). 밖에 연 서버에서는 https 가 아닌 로그인 주소를 받지 않는다."""
    if settings.public and not s.login_url.startswith("https://"):
        raise ValueError("밖에 연 서버에서는 https 로그인 주소만 쓸 수 있어요")
    _SITES[s.key] = s
    return s


def site(key: str) -> Site | None:
    return _SITES.get(key)


def sites() -> list[Site]:
    return list(_SITES.values())
