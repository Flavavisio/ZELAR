begin;
alter table public.z_sites add column emergency_contacts jsonb not null default '[]';
create table public.z_alerts(
 id uuid primary key default gen_random_uuid(), company_id uuid not null, client_id uuid not null, site_id uuid not null,
 device_id uuid not null, room text not null, kind text not null check(kind in ('fall','suspected')), occurred_at timestamptz not null,
 foreign key(company_id,client_id,site_id) references public.z_sites(company_id,client_id,id),
 unique(device_id,kind,occurred_at));
create index z_alerts_recent on public.z_alerts(company_id,occurred_at desc);
alter table public.z_alerts enable row level security;
revoke all on public.z_alerts from public,anon,authenticated;
grant select,insert,update on public.z_alerts to service_role;
commit;