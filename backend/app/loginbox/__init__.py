"""로그인 부품. 선생님이 맡긴 비밀번호를 여는 유일한 곳이다.

비밀번호가 지나는 길은 이렇다.
1. 화면(브라우저)이 public_key() 로 받은 공개키로 아이디와 비밀번호를 암호화한다(WebCrypto). 이 암호문을 '봉투'라고 부른다.
2. 서버와 DB 는 봉투만 받아서 보관한다(app/sitelogins.py). 열 수 없다.
3. 로그인할 때 fill_login() 이 봉투를 열어, 그 사이트의 로그인 화면에 코드로 직접 채우고 보낸다. 연 값은 이 부품 밖으로 나가지 않는다.

그래서 이 부품이 밖에 내놓는 것은 넷뿐이고, 어느 것도 비밀번호를 돌려주지 않는다.
- available()            쓸 수 있는가(여는 열쇠가 있는가)
- public_key()           화면이 암호화에 쓸 공개키
- verify(봉투, …)         이 봉투가 열리고 아이디·비밀번호가 들어 있는가(참/거짓만)
- fill_login(page, …)    로그인 화면에 채우고 보낸 뒤 결과를 한 낱말로 알린다(ok, challenge, bad_credentials, …)

지키는 것
- 여는 열쇠(개인키)는 DB 에 없다. 배포한 서버는 비밀값(LOGIN_SEAL_PRIVATE_KEY)에서, 내 컴퓨터는 저장소 밖으로 나가지 않는 파일(.local-keys/)에서 읽는다.
- 비밀번호는 그 사이트가 정한 로그인 주소(sites.py 의 login_hosts)에만 넣는다. 다른 주소의 화면에는 넣지 않는다.
- 예외 문구, 로그, 돌려주는 값 어디에도 연 값을 넣지 않는다.
- 이 부품 밖의 코드는 개인키를 읽거나 봉투를 열지 않는다(tests/test_loginbox.py 가 소스에서 확인한다).

나중에 이 부품을 브라우저와 함께 증명된 격리 환경으로 옮길 때는 이 넷의 안쪽만 바뀐다. 화면 쪽 암호화(봉투 형식과 공개키로 감싸는 방식)는 그대로다.
그때는 공개키가 격리 환경의 것이 되고, fill_login 이 받는 page 가 격리 환경 안 브라우저의 것이 된다.
"""

from .box import available, fill_login, public_key, verify
from .sites import Site, register_site, site, sites

__all__ = ["available", "fill_login", "public_key", "verify", "Site", "register_site", "site", "sites"]
