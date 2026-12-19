-- Single-household pilot. No direct access from the browser.
create table public.zelar_fp2_link (
  owner_id uuid primary key references auth.users(id) on delete cascade,
  sealed text not null,
  revision uuid not null default gen_random_uuid()
);
alter table public.zelar_fp2_link enable row level security;
revoke all on public.zelar_fp2_link from public, anon, authenticated;
grant select,insert,update on public.zelar_fp2_link to service_role;
