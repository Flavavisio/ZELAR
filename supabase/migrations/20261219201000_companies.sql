begin;
create table public.z_companies(
 id uuid primary key default gen_random_uuid(), name text not null,
 email text unique not null, admin_id uuid unique references auth.users(id),
 price integer check(price between 0 and 100000000), enabled boolean not null default true,
 created_at timestamptz not null default now());
create table public.z_clients(
 id uuid primary key default gen_random_uuid(), company_id uuid not null references public.z_companies,
 name text not null, account text unique not null, sealed text, revision uuid not null default gen_random_uuid(),
 unique(company_id,id));
create table public.z_sites(
 id uuid primary key default gen_random_uuid(), company_id uuid not null, client_id uuid not null,
 name text not null, active boolean not null default false,
 foreign key(company_id,client_id) references public.z_clients(company_id,id),
 unique(company_id,client_id,id));
create table public.z_devices(
 id uuid primary key default gen_random_uuid(), company_id uuid not null, client_id uuid not null,
 site_id uuid not null, slot smallint not null check(slot between 1 and 4),
 did text not null unique, room text not null, name text not null,
 foreign key(company_id,client_id,site_id) references public.z_sites(company_id,client_id,id),
 unique(site_id,slot));
create table public.z_periods(
 id uuid primary key default gen_random_uuid(), company_id uuid not null, client_id uuid not null,
 site_id uuid not null, started_at timestamptz not null default now(), ended_at timestamptz,
 foreign key(company_id,client_id,site_id) references public.z_sites(company_id,client_id,id));
create unique index z_one_open_period on public.z_periods(site_id) where ended_at is null;
create function public.z_track_activation() returns trigger language plpgsql set search_path='' as $$
begin
 if new.active then
  insert into public.z_periods(company_id,client_id,site_id) values(new.company_id,new.client_id,new.id);
 else
  update public.z_periods set ended_at=now() where site_id=new.id and ended_at is null;
 end if;
 return new;
end $$;
revoke all on function public.z_track_activation() from public,anon,authenticated;
create trigger z_track after update of active on public.z_sites for each row when(old.active is distinct from new.active) execute function public.z_track_activation();
alter table public.z_companies enable row level security;
alter table public.z_clients enable row level security;
alter table public.z_sites enable row level security;
alter table public.z_devices enable row level security;
alter table public.z_periods enable row level security;
revoke all on public.z_companies,public.z_clients,public.z_sites,public.z_devices,public.z_periods from public,anon,authenticated;
grant select,insert,update on public.z_companies,public.z_clients,public.z_sites,public.z_devices,public.z_periods to service_role;
grant delete on public.z_devices to service_role;
commit;
