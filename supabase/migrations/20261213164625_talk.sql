-- 아이영어톡: 사용량 제한과 음성 캐시.
-- 두 테이블 모두 RLS를 켜고 정책을 두지 않는다 → service role(함수)만 읽고 쓴다.

create table public.talk_usage (
  day date not null,
  device_id text not null,
  count int not null default 0,
  primary key (day, device_id)
);
alter table public.talk_usage enable row level security;

create table public.tts_usage (
  month text primary key,
  chars int not null default 0
);
alter table public.tts_usage enable row level security;

-- 한도 확인과 증가를 한 번에 한다. 나눠서 하면 동시에 들어온 요청이 한도를 넘길 수 있다.
create function public.consume_talk(p_device text, p_device_limit int, p_total_limit int)
returns json
language plpgsql
set search_path = ''
as $$
declare
  v_day date := (now() at time zone 'Asia/Seoul')::date;
  v_device int;
  v_total int;
begin
  perform pg_advisory_xact_lock(hashtext('talk_usage'));
  select coalesce(sum(count), 0), coalesce(sum(count) filter (where device_id = p_device), 0)
    into v_total, v_device
    from public.talk_usage where day = v_day;
  if v_device >= p_device_limit then
    return json_build_object('allowed', false, 'reason', 'device', 'remaining', 0);
  end if;
  if v_total >= p_total_limit then
    return json_build_object('allowed', false, 'reason', 'total', 'remaining', 0);
  end if;
  insert into public.talk_usage (day, device_id, count) values (v_day, p_device, 1)
    on conflict (day, device_id) do update set count = public.talk_usage.count + 1;
  return json_build_object('allowed', true, 'remaining', p_device_limit - v_device - 1);
end;
$$;

-- 이번 달 글자 수에 p_chars를 더해도 한도 안이면 더하고 true.
create function public.reserve_tts(p_chars int, p_limit int)
returns boolean
language plpgsql
set search_path = ''
as $$
declare
  v_month text := to_char(now() at time zone 'Asia/Seoul', 'YYYY-MM');
begin
  insert into public.tts_usage (month) values (v_month) on conflict do nothing;
  update public.tts_usage set chars = chars + p_chars
    where month = v_month and chars + p_chars <= p_limit;
  return found;
end;
$$;

revoke execute on function public.consume_talk(text, int, int) from public, anon, authenticated;
revoke execute on function public.reserve_tts(int, int) from public, anon, authenticated;
grant execute on function public.consume_talk(text, int, int) to service_role;
grant execute on function public.reserve_tts(int, int) to service_role;

-- 만든 MP3는 누구나 들을 수 있고, 올리는 것은 함수만 한다(쓰기 정책 없음).
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('talk-audio', 'talk-audio', true, 1048576, array['audio/mpeg'])
on conflict (id) do nothing;
