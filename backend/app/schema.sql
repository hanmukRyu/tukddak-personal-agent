-- 개인 비서 데모 스키마. 시작할 때마다 실행되므로 모두 멱등이다.
-- 모든 데이터는 user_id 로 나뉜다. 로그인한 사용자는 뚝딱 계정의 id, 로그인을 끈 서버는 'demo' 한 명이다(app/db.py 의 uid).

create table if not exists settings (
  user_id text primary key,
  persona_name text not null default '뚝딱',
  persona_tone text not null default '다정하고 간결한 존댓말. 필요한 것만 말한다.',
  memory_enabled boolean not null default true,
  proactive_daily_cap int not null default 3,
  time_offset_minutes int not null default 0,
  updated_at timestamptz not null default now()
);

-- 기억 항목. 지우지 않고 invalidated_at 을 찍는다. 사용자가 삭제하면 실제로 지운다.
create table if not exists memories (
  id bigserial primary key,
  user_id text not null,
  kind text not null,                 -- profile | preference | fact | episode
  scope text not null default 'global',
  content text not null,
  meta jsonb not null default '{}',
  provenance text not null,           -- user_said | inferred | user_edited
  confidence real not null default 1.0,
  source_thread_id bigint,
  valid_from timestamptz not null default now(),
  invalidated_at timestamptz,
  invalidated_reason text,
  superseded_by bigint,
  last_used_at timestamptz,
  created_at timestamptz not null default now()
);
create index if not exists memories_active on memories (user_id) where invalidated_at is null;

create table if not exists threads (
  id bigserial primary key,
  user_id text not null,
  title text not null default '새 대화',
  kind text not null default 'chat',  -- chat | briefing | usage(뚝딱 담당이 남긴 정리)
  tainted boolean not null default false, -- 신뢰할 수 없는 외부 내용을 읽은 대화
  ended_at timestamptz,
  extracted_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists messages (
  id bigserial primary key,
  thread_id bigint not null references threads(id) on delete cascade,
  role text not null,                 -- user | assistant | event
  content text not null,
  meta jsonb not null default '{}',
  created_at timestamptz not null default now()
);
create index if not exists messages_thread on messages (thread_id, id);

-- 작업 카드. 실행은 DBOS 워크플로가 맡는다.
create table if not exists tasks (
  id bigserial primary key,
  user_id text not null,
  thread_id bigint,
  title text not null,
  kind text not null,
  input jsonb not null,
  status text not null default 'queued', -- queued | running | done | failed | cancelled
  progress int not null default 0,
  steps jsonb not null default '[]',
  result text,
  workflow_id text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- 승인 카드. 승인 버튼으로만 실행된다.
create table if not exists approvals (
  id bigserial primary key,
  user_id text not null,
  thread_id bigint,
  tool text not null,
  tool_version text not null,
  args jsonb not null,
  tier text not null,
  preview text not null,
  tainted boolean not null default false,
  status text not null default 'pending', -- pending | executing | done | failed | rejected | expired
  expires_at timestamptz not null,
  decided_at timestamptz,
  result jsonb,
  created_at timestamptz not null default now()
);

-- 부작용 원장: 같은 step_key 의 부작용은 한 번만 일어난다.
create table if not exists side_effect_ledger (
  id bigserial primary key,
  step_key text not null unique,
  tool text not null,
  status text not null,               -- started | done | failed
  result jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- 감사 기록. 수정·삭제를 트리거로 막는다.
create table if not exists audit_log (
  id bigserial primary key,
  user_id text not null,
  thread_id bigint,
  tool text not null,
  tool_version text not null,
  tier text not null,
  args_hash text not null,
  outcome text not null,
  approval_id bigint,
  tainted boolean not null default false,
  detail jsonb not null default '{}',
  created_at timestamptz not null default now()
);
create or replace function audit_log_immutable() returns trigger language plpgsql as $fn$
begin
  raise exception 'audit_log is append-only';
end;
$fn$;
create or replace trigger audit_log_no_update before update or delete on audit_log
  for each row execute function audit_log_immutable();

-- 턴마다 한 줄의 기록(app/turnlog.py). 대화의 글은 없다: 숫자, 도구 이름, 글에서 미리 뽑아 둔 표시 두 개뿐이다.
create table if not exists turn_log (
  id bigserial primary key,
  user_id text not null,
  thread_id bigint,
  message_id bigint,                         -- 이 턴이 남긴 비서의 답
  kind text not null default 'turn',         -- turn: 선생님의 말에 답했다. followup: 승인받은 읽기의 결과로 이어서 답했다
  model text not null default '',
  total_ms integer,                          -- 서버가 말을 받은 때부터 답을 적을 때까지
  first_text_ms integer,                     -- 받은 때부터 첫 글자가 나가기까지
  prep_ms integer,                           -- 받은 때부터 모델을 처음 부르기까지
  model_calls integer not null default 0,    -- 대화 모델을 부른 횟수(다시 시도 포함)
  retries integer not null default 0,
  input_tokens integer,                      -- 대화 모델의 토큰. 모델이 알려 주지 않으면 비어 있다
  cached_tokens integer,                     -- 입력 가운데 캐시에서 읽은 것
  output_tokens integer,
  side jsonb not null default '{}',          -- 도구별 calls/input/cached/output/ms + usage_known/usage_unknown/pending_calls/pending_jobs
  tools jsonb not null default '[]',         -- [{name, status(ok|error|asked|approval), ms, miss?(말한 교재가 뚝딱에 없었다)}]
  tool_errors integer not null default 0,
  approvals integer not null default 0,      -- 이 턴에 뜬 확인 카드 수
  hit_round_cap boolean not null default false,
  error text,                                -- 비식별 오류 분류와 진단 번호. 예외 원문·SQL 파라미터는 남기지 않는다
  hands_back boolean not null default false,     -- 답이 선생님께 넘기는 말로 끝났다
  user_corrects boolean not null default false,  -- 선생님의 이 말이 바로잡는 말이었다("아니", "그게 아니라")
  created_at timestamptz not null default now()
);
alter table turn_log add column if not exists long_english boolean not null default false;   -- 답에 지문만 한 영어 글이 들었다(글은 적지 않는다)
alter table turn_log add column if not exists asks_keep boolean not null default false;      -- 선생님의 이 말이 넣어 달라(등록, 저장)는 말이었다
create index if not exists turn_log_created on turn_log (created_at);
create index if not exists turn_log_user on turn_log (user_id, id);

create table if not exists routines (
  id bigserial primary key,
  user_id text not null,
  kind text not null,                 -- morning_briefing
  name text not null,
  time_of_day text not null,          -- HH:MM (Asia/Seoul)
  enabled boolean not null default false,
  last_run_date date,
  created_at timestamptz not null default now(),
  unique (user_id, kind)
);

create table if not exists proactive_cards (
  id bigserial primary key,
  user_id text not null,
  category text not null default 'general',
  title text not null,
  body text not null,
  suggested_prompt text,
  score real not null default 0.5,
  status text not null default 'new',  -- new | accepted | dismissed | stopped
  dedupe_key text unique,
  created_at timestamptz not null default now(),
  decided_at timestamptz
);

create table if not exists notifications (
  id bigserial primary key,
  user_id text not null,
  kind text not null,
  title text not null,
  body text not null default '',
  ref jsonb not null default '{}',
  read_at timestamptz,
  created_at timestamptz not null default now()
);

-- 사람에게 넘기기(로그인·본인인증·결제).
create table if not exists handoffs (
  id bigserial primary key,
  user_id text not null,
  thread_id bigint,
  url text not null,
  reason text not null,
  status text not null default 'open',
  created_at timestamptz not null default now()
);

-- 가짜 캘린더(구글 키가 없을 때). 화면에 "가짜"로 표시된다.
create table if not exists fake_calendar_events (
  id bigserial primary key,
  user_id text not null,
  summary text not null,
  start_at timestamptz not null,
  end_at timestamptz not null,
  attendees jsonb not null default '[]',
  location text,
  created_by_agent boolean not null default false,
  created_at timestamptz not null default now()
);

-- 구글 OAuth 토큰(데모: 평문 대신 Fernet 암호문). 실서비스는 KMS 봉투 암호화.
create table if not exists connections (
  user_id text not null,
  provider text not null,
  token_ciphertext text not null,
  scopes text not null,
  updated_at timestamptz not null default now(),
  primary key (user_id, provider)
);

create table if not exists kv (
  key text primary key,
  value jsonb not null,
  updated_at timestamptz not null default now()
);

-- 2차: 대화 품질 개선
alter table threads add column if not exists summary text;
alter table threads add column if not exists private boolean not null default false;   -- 잊어 달라는 말이 오간 대화
alter table threads add column if not exists seen_urls jsonb not null default '[]';    -- 이 대화의 웹 검색 결과 주소

-- 메모·목록(장보기 목록, 정리한 계획 등). 사용자가 다시 꺼내 볼 수 있다.
create table if not exists notes (
  id bigserial primary key,
  user_id text not null,
  title text not null,
  content text not null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
-- 잊은 정보가 든 문서는 선생님의 메모함에 남기되 모델은 다시 읽지 않는다.
alter table notes add column if not exists context_hidden boolean not null default false;
alter table notes add column if not exists source_thread_id bigint;
alter table proactive_cards add column if not exists detail text;   -- 미리 찾아본 내용(웹에서 온 것)

alter table settings add column if not exists persona_color text not null default 'green';   -- 캐릭터 색(화면 전체의 색이 따라 바뀐다)
alter table settings add column if not exists persona_look text not null default 'blob';     -- 캐릭터 모양: blob(말랑이), mallet(망치연필), stamp(도장)
alter table proactive_cards add column if not exists emoji text;   -- 둘러보기 목록에 붙는 이모지 하나

-- 링크 미리보기(제목과 대표 그림). 그림은 서버가 받아 두고 화면에는 우리 주소로 내준다.
create table if not exists link_previews (
  url text primary key,
  title text,
  site text,
  image_type text,
  image bytea,
  ok boolean not null default false,
  fetched_at timestamptz not null default now()
);

-- 뚝딱 자료 만들기: 끝난 작업의 결과(만든 수, 환불, 문제지 주소, 첫 문항)와, 제안 카드에 붙는 만들기 계획
alter table tasks add column if not exists outcome jsonb;
alter table proactive_cards add column if not exists action jsonb;

-- 뚝딱 담당이 정리한 사용 기록(app/steward.py). 선생님마다 한 줄. issued 는 이 담당이 적은 기억 줄(항목 → 기억 번호)이다.
create table if not exists usage_profiles (
  user_id text primary key,
  state text not null,                -- history | few | no_sheets | no_folder
  data jsonb not null,
  fingerprint text not null,
  issued jsonb not null default '{}',
  announced jsonb not null default '{}',
  analyzed_at timestamptz not null
);

-- 기출로 정해 둔 학교·학년 세팅(app/examsetup.py). 선생님이 올린 학교 기출을 뚝딱이 분석한 결과를 정해진 칸으로 기억한다.
-- 문장으로 된 기억(memories)이 아니다: 유형 번호, 문항 수, 난이도 건수만 들어가므로 자료 속 글이 섞일 수 없다.
create table if not exists exam_setups (
  id bigserial primary key,
  user_id text not null,
  folder_key text not null,                    -- '학교_학년' (뚝딱의 학교·학년 폴더와 같은 열쇠)
  school text not null,
  grade int not null,
  exams jsonb not null default '[]',           -- 근거가 된 기출들: [{extraction_id, label, exam_kind, questions, expected, missing, accepted_partial}]
  profile_id text,                             -- 뚝딱의 출제 분석 번호
  type_counts jsonb not null default '[]',     -- 유형별 문항 수: [{type_id, count}] (뚝딱이 만들 수 있는 유형만)
  unsupported jsonb not null default '[]',     -- 뚝딱이 아직 만들지 않는 유형: [{label, count}]
  difficulty_counts jsonb not null default '{}',   -- 뚝딱이 문항마다 가늠한 난이도의 건수: {"상": n, "중": n, "하": n}
  weak boolean not null default false,         -- 근거가 약하다(유형이 모두 한두 문항)
  type_ids jsonb not null default '[]',        -- 분석으로 켜 둔 유형
  difficulties jsonb not null default '[]',    -- 분석으로 켜 둔 난이도
  edited jsonb,                                -- 선생님이 고친 값: {type_ids?, difficulties?}. 있으면 이것이 앞선다
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (user_id, folder_key)
);

alter table exam_setups add column if not exists analyzed_at timestamptz;      -- 분석이 끝난 때. updated_at 은 선생님이 값을 고쳐도 바뀐다. 이 칸을 넣기 전의 세팅은 비어 있다

-- 사용자별 데이터 분리
alter table settings add column if not exists last_seen_at timestamptz not null default now();   -- 마지막으로 들어온 때(뒤에서 도는 제안은 최근에 온 사람 것만 만든다)
alter table proactive_cards drop constraint if exists proactive_cards_dedupe_key_key;            -- 같은 제안 키를 두 사람이 따로 가질 수 있다
create unique index if not exists proactive_cards_user_dedupe on proactive_cards (user_id, dedupe_key);
create index if not exists threads_user on threads (user_id, updated_at desc);
create index if not exists tasks_user on tasks (user_id, id desc);
create index if not exists approvals_user on approvals (user_id, id desc);
create index if not exists notifications_user on notifications (user_id, id desc);
-- 사용자별 값은 kv 의 키 앞에 'u:<사용자>:' 를 붙인다. 예전 한 벌짜리 값은 로컬 사용자 것으로 옮긴다.
update kv set key = 'u:demo:' || key where key in ('forget_requests', 'proactive_last')
  and not exists (select 1 from kv k2 where k2.key = 'u:demo:' || kv.key);

-- 선생님이 보낸 자료(사진, PDF, 한글 파일, 웹 주소, 붙여 넣은 지문). app/materials.py
-- 원본(data)과 미리보기(thumb)는 보관 기간(ATTACH_KEEP_DAYS, 기본 7일)이 지나면 지운다. 읽어 낸 글(reading)은 그 대화가 있는 동안 남는다.
create table if not exists attachments (
  id bigserial primary key,
  user_id text not null,
  thread_id bigint,                   -- 보낸 대화(보내기 전에는 비어 있다)
  kind text not null,                 -- image | pdf | hwpx | text | url
  name text not null,
  mime text not null default '',
  size int not null default 0,
  sha text not null default '',
  data bytea,                         -- 원본
  thumb bytea,                        -- 대화에 보여 줄 작은 그림(JPEG)
  url text,                           -- 웹 주소로 받은 자료의 주소
  status text not null default 'reading',   -- reading | ready | failed | deleted
  error text,                         -- 읽지 못한 까닭(선생님께 보여 주는 말)
  reading jsonb,                      -- 자료 담당이 읽어 낸 것(종류, 문항과 지문, 한 줄 요약)
  created_at timestamptz not null default now(),
  read_at timestamptz,
  purged_at timestamptz               -- 원본을 지운 때
);
alter table attachments add column if not exists found_on jsonb;   -- 웹페이지에 붙어 있던 파일을 받았을 때 그 페이지(이름과 주소). 확인 카드의 '읽어 온 곳'에 쓴다
create index if not exists attachments_user on attachments (user_id, id desc);
create index if not exists attachments_thread on attachments (thread_id);

-- 자료로 한 일의 결과(정답과 풀이, 해석본). 대화의 카드가 이것을 펼쳐 보여 준다.
create table if not exists material_works (
  id bigserial primary key,
  user_id text not null,
  thread_id bigint,
  kind text not null,                 -- solve | translate
  title text not null,
  content text not null,              -- 빈 줄로 나눈 문단. <b>굵게</b>와 <u>밑줄</u>만 쓴다
  meta jsonb not null default '{}',
  created_at timestamptz not null default now()
);
create index if not exists material_works_user on material_works (user_id, id desc);

-- 첫 화면 담당(app/starter.py): 빈 대화 첫 화면에 보여 줄 부탁.
create table if not exists starters (
  id bigserial primary key,
  user_id text not null,
  batch text not null,                -- 한 번에 고른 묶음(starter_runs.batch). 처음 온 선생님께 보여 주는 기본 문구는 'intro'
  source text not null default 'agent',   -- agent: 기억에서 고른 것 | card: 먼저 건네는 제안(proactive_cards)을 옮긴 것 | intro: 기본 문구
  type text not null,                 -- 유형(starter.TYPES). 선생님의 반응은 유형별로 모은다
  text text not null,                 -- 버튼의 글. 누르면 선생님의 말로 그대로 보내진다
  hint text not null default '',      -- 왜 지금인지 한마디(버튼 위에 작게 보인다)
  reason text not null default '',    -- 고른 까닭(기록용. 화면에 보이지 않는다)
  basis jsonb not null default '[]',  -- 근거로 삼은 것(mem:12, exam:…, card:3)
  key text not null,                  -- 같은 제안을 가리는 열쇠(유형:대상:날짜)
  score real not null default 0,
  expires_on date,                    -- 이 날이 지나면 권하지 않는다(마감, 시험 날짜)
  card_id bigint,                     -- source='card' 일 때 그 제안 카드
  status text not null default 'ready',   -- ready | replaced(새 묶음이 대신함) | picked(누름) | missed(같은 일을 직접 써서 부탁함) | worn(여러 날 보고도 안 누름) | closed(근거가 사라짐)
  created_at timestamptz not null,
  decided_at timestamptz
);
create index if not exists starters_user on starters (user_id, status, id desc);

-- 첫 화면의 제안이 선생님 눈에 실제로 보인 한 번(화면에 2초 넘게 떠 있었다)과 그 뒤에 선생님이 한 일.
create table if not exists starter_views (
  id bigserial primary key,
  user_id text not null,
  shown jsonb not null,               -- 그때 보인 것: [{id, type, source}]; 모델 문구와 key를 복제하지 않는다
  outcome text not null default 'open',   -- open(아직 아무것도 안 함. 그대로 시간이 지나면 '보고 떠남'으로 센다) | picked | typed_same | typed_other
  picked_id bigint,
  asked_type text,                    -- 누른 제안의 유형, 또는 직접 써서 보낸 첫마디의 유형(가릴 수 있을 때)
  seen_at timestamptz not null,
  decided_at timestamptz
);
create index if not exists starter_views_user on starter_views (user_id, id desc);

-- 고를 때마다 남기는 기록: 그때의 유형별 상태와, 후보마다 왜 실었고 왜 뺐는지.
create table if not exists starter_runs (
  id bigserial primary key,
  user_id text not null,
  batch text not null,
  reason text not null,               -- 무엇 때문에 다시 골랐는가(login, memory, picked, tick …)
  fingerprint text not null,          -- 재료가 그대로인지 가리는 값. 같으면 모델을 부르지 않는다
  standing jsonb not null default '{}',   -- 유형별 상태(무시 점수, 덜 권함·쉼, 까닭)
  candidates jsonb not null default '[]', -- 후보와 판정(kept | dropped + 까닭)
  created_at timestamptz not null
);
create index if not exists starter_runs_user on starter_runs (user_id, id desc);

-- 같은 사용자 설정 행으로 기억 삭제/설정 변경과 첫 화면 게시를 직렬화한다.
alter table settings add column if not exists starter_revision bigint not null default 0;
alter table settings add column if not exists starter_feedback_revision bigint not null default 0;
alter table proactive_cards add column if not exists starter_revision bigint not null default -1;
alter table proactive_cards alter column starter_revision set default -1;
alter table starter_runs add column if not exists decision_fingerprint text;
alter table starters add column if not exists lead text not null default '';   -- 맨 위에 실리면 첫 화면에서 뚝딱이 먼저 건네는 한마디
-- 예전 선택 결과는 삭제된 입력의 출처와 게시 시점을 증명할 수 없다.
-- 배치/노출만 한 번 폐기한다. 대화, 기억, 제안 카드 원본 및 선호는 바꾸지 않는다.
do $$
begin
  if not exists (select 1 from kv where key='migration:starter-privacy-v1') then
    delete from kv where key in (
      select 'u:' || user_id || ':starter:ran' from starter_runs where decision_fingerprint is null
    );
    delete from starters s where s.source <> 'intro' and not exists (
      select 1 from starter_runs r
      where r.user_id=s.user_id and r.batch=s.batch and r.decision_fingerprint is not null
    );
    delete from starter_runs where decision_fingerprint is null;
    -- 예전 버전이 복제한 모델의 자유 텍스트 key를 노출 기록에서 지운다.
    update starter_views v
    set shown = (select coalesce(jsonb_agg(e.value - 'key' order by e.n), '[]'::jsonb)
                 from jsonb_array_elements(v.shown) with ordinality e(value, n))
    where jsonb_path_exists(v.shown, '$[*].key');
    insert into kv (key, value) values ('migration:starter-privacy-v1', 'true'::jsonb) on conflict do nothing;
  end if;
end $$;

-- 채팅 하나(app/segments.py): 선생님마다 채팅은 하나다. threads 의 한 행은 그 채팅의 '구간'(한 가지 이야기가 이어지는 토막)이고,
-- 화면은 그 선생님의 모든 구간의 메시지를 번호순으로 이어 보여 준다. 예전에 따로 열던 대화들은 그대로 지난 구간이 된다(행을 옮기거나 고치지 않는다).
alter table threads add column if not exists notes text;                             -- 구간 메모: 이 이야기로 돌아왔을 때 되묻지 않게 하는 구체적인 사실(범위, 문항 수, 정한 것, 남은 일)
alter table threads add column if not exists keywords jsonb not null default '[]';   -- 이 구간을 찾을 때 쓰는 낱말
-- 잊어 달라는 말이 오간 구간, 잊을 낱말이 남은 구간은 닫는다(closed): 다시 이어지지 않는다. private 은 그보다 약하다: 지난 이야기 목록과 찾기에서 빠지고
-- 다른 이야기에서 그 구간으로 돌아갈 수 없지만, 선생님이 바로 그 이야기를 하던 중이면 이어 갈 수는 있다(기억 하나를 지웠다고 하던 이야기가 끊기지 않게).
alter table threads add column if not exists closed boolean not null default false;

-- 맡긴 사이트 계정(app/sitelogins.py). 선생님이 설정 화면에서 맡긴 아이디·비밀번호와, 그 계정으로 로그인한 브라우저 상태를 둔다.
-- sealed: 화면(브라우저)이 공개키로 암호화한 봉투다. 서버와 DB 는 이 암호문만 본다. 여는 열쇠는 DB 에 없고, 로그인 부품(app/loginbox)만 쥔다.
-- session_ciphertext: 로그인된 브라우저 상태(쿠키 등)를 서버 키(Fernet)로 암호화한 것. 새 브라우저에 다시 넣어 이어 쓴다.
-- 연결을 끊으면 행을 지운다(비밀번호 봉투와 세션이 함께 사라진다).
create table if not exists site_logins (
  user_id text not null,
  site text not null,
  label text not null default '',            -- 화면에 보여 줄 가린 아이디(ab****). 화면이 만들어 보낸다
  sealed jsonb not null,
  session_ciphertext text,
  status text not null default 'new',        -- new(아직 로그인해 보지 않음) | ok | needs_human(추가 확인이 떠서 선생님을 기다림) | bad_credentials
  last_login_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  primary key (user_id, site)
);
-- 넘기기 카드가 가리키는, 비서가 쓰던 브라우저(app/websession.py). 선생님이 우리 화면 안에서 그 브라우저를 직접 조작한다.
alter table handoffs add column if not exists live_session text;
alter table handoffs add column if not exists task text;      -- 이 넘기기를 낳은 부탁(선생님이 직접 하신 뒤 이어서 할 일)

-- 이 앱에서 시작한 크레딧 충전(app/credits.py). 주문 번호와 금액은 서버가 정해 여기 적고, 승인할 때 이 줄과 견준다.
create table if not exists credit_orders (
  id bigserial primary key,
  user_id text not null,
  order_id text not null unique,             -- 토스와 뚝딱에 보내는 주문 번호. 뚝딱 웹과 같은 모양(pack3000-q1_<ms>_<rand>)
  pack_id text not null,
  amount integer not null,                   -- 원
  credits integer not null,
  test boolean not null default false,       -- 테스트 열쇠로 한 결제. 크레딧이 들어오지 않는다
  thread_id bigint,                          -- 결과를 남길 대화 구간
  status text not null default 'pending',    -- pending | confirming | done | failed | uncertain
  payment_key text,
  result jsonb,
  created_at timestamptz not null default now(),
  claimed_at timestamptz,                    -- 승인을 시작한 때. 승인하다 서버가 죽은 주문을 가려낸다
  decided_at timestamptz
);
alter table credit_orders add column if not exists claimed_at timestamptz;
create index if not exists credit_orders_user on credit_orders (user_id, id desc);

-- 선생님의 맥(뚝딱 조교 맥 앱. app/device.py). 계정마다 한 대다.
create table if not exists devices (
  user_id text primary key,
  device_id text not null,                   -- 맥 앱이 만든 기기 번호(UUID)
  key_hash text not null,                    -- 맥 앱이 키체인에 둔 열쇠의 해시. 시킬 일을 가져가고 결과를 돌려줄 때 확인한다
  name text not null default '',
  app_version text not null default '',
  capabilities jsonb not null default '{}',  -- 맥 앱의 설정에서 켠 것: {"folders": ["문서"], "notes": true, "calendar": true}
  paused boolean not null default false,
  created_at timestamptz not null,
  last_seen_at timestamptz not null,         -- 마지막으로 시킬 일을 물어 온 때(켜져 있는지, 오래 오지 않았는지를 이것으로 본다)
  calendar_from timestamptz,                 -- 맥이 보내 둔 일정 사본의 기간
  calendar_to timestamptz,
  calendar_synced_at timestamptz
);
-- 이 맥을 등록한 실제 시각. created_at 은 데모 시계(db.now())로 적혀서, 실제 시각으로 적히는 활동 기록(audit_log.created_at)과 견줄 수 없다.
alter table devices add column if not exists registered_at timestamptz not null default now();
-- 맥에게 시킨 일. 도구가 적고 맥 앱이 가져가 결과를 돌려준다.
create table if not exists device_requests (
  id bigserial primary key,
  user_id text not null,
  device_id text not null,
  op text not null,                          -- files.search | files.read | notes.search | notes.read | calendar.list | calendar.add | calendar.update | calendar.delete
  args jsonb not null default '{}',
  status text not null default 'pending',    -- pending | taken | done | failed
  result jsonb,
  error jsonb,
  created_at timestamptz not null,
  expires_at timestamptz not null,
  done_at timestamptz
);
create index if not exists device_requests_waiting on device_requests (user_id, device_id, status);
-- 맥 캘린더의 사본. 맥이 꺼져 있어도 일정을 읽게 한다(브리핑, 첫 화면). 쓰기는 맥에 직접 시킨다.
create table if not exists device_calendar_events (
  id bigserial primary key,                  -- 비서와 화면이 쓰는 일정 번호
  user_id text not null,
  eid text not null,                         -- 맥의 일정 번호
  occurrence timestamptz not null,           -- 그 회차의 원래 시작 시각(되풀이되는 일정에서 한 번을 가린다)
  summary text not null default '',
  start_at timestamptz not null,
  end_at timestamptz not null,
  all_day boolean not null default false,
  location text,
  calendar text not null default '',         -- 맥에서 이 일정이 든 캘린더의 이름
  editable boolean not null default true,
  from_others boolean not null default false, -- 남이 만든 일정(초대받은 일정, 구독 캘린더). 제목과 장소는 남이 쓴 글이다
  attendees jsonb not null default '[]',
  created_by_agent boolean not null default false,
  unique (user_id, eid, occurrence)
);
create index if not exists device_calendar_events_when on device_calendar_events (user_id, start_at);
-- 맥 캘린더의 일정 번호는 10억부터 센다(app/calendar.py 의 DEVICE_EVENT_ID_BASE). 데모 캘린더(fake_calendar_events)의 번호와 겹치면
-- 대화에 남은 옛 번호(되돌리기 단추, 비서가 본 event_id, 첫 화면 제안의 근거)가 다른 캘린더의 일정을 가리킨다.
alter sequence device_calendar_events_id_seq start with 1000000000;
select setval('device_calendar_events_id_seq', 1000000000, false) where (select last_value from device_calendar_events_id_seq) < 1000000000;
-- 신뢰 표시가 맥에서 읽은 것만으로 생겼는가(맥의 파일·메모·일정). 바깥 내용(웹, 보낸 자료)이 들어오면 false 로 돌아간다.
-- 맥 도구는 바깥 내용이 들어온 대화에서만 확인 카드를 거친다(app/mactools.py).
alter table threads add column if not exists tainted_by_mac_only boolean not null default false;

-- 채팅에서 글로 써 드린 자료를 PDF 로 받을 때 찍는 글(app/draftfile.py). 받기 카드를 붙인 그때의 모습을 적어 둔다:
-- 뒤에 메모를 고치거나 같은 제목의 카드를 다시 보여 줘도 그 카드로 받는 파일은 선생님이 그때 본 그대로다.
create table if not exists draft_files (
  id bigserial primary key,
  user_id text not null,
  thread_id bigint,
  title text not null,
  doc jsonb not null,                          -- {"kind":"card","card":{title,summary,blocks}} 또는 {"kind":"note","text":마크다운}
  source jsonb not null default '{}',          -- 어디서 왔는지: {"message_id": n} 또는 {"note_id": n}
  created_at timestamptz not null default now()
);
create index if not exists draft_files_user on draft_files (user_id, id);
