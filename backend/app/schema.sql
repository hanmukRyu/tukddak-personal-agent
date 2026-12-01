-- 개인 비서 데모 스키마. 시작할 때마다 실행되므로 모두 멱등이다.
-- 데모는 사용자 한 명('demo')만 쓴다. 실서비스에서는 user_id 에 RLS 를 건다.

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
  kind text not null default 'chat',  -- chat | briefing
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
alter table proactive_cards add column if not exists detail text;   -- 미리 찾아본 내용(웹에서 온 것)

alter table settings add column if not exists persona_color text not null default 'green';   -- 캐릭터 색(화면 전체의 색이 따라 바뀐다)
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
