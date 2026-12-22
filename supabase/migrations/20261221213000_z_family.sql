alter table public.z_sites add column floorplan jsonb;
create table public.z_family (
 site_id uuid references public.z_sites(id) on delete cascade not null,
 email text not null, primary key(site_id,email)
);
alter table public.z_family enable row level security;
revoke all on public.z_family from public,anon,authenticated;
grant select,insert,delete on public.z_family to service_role;