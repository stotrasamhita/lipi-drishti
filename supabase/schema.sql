-- lipi-dṛṣṭi shared review: run once in the Supabase SQL editor (safe to run again).
-- Everyone may read; only GitHub users listed in `reviewers` may write decisions.
-- docs/COLLABORATE.md explains the setup.

create table if not exists public.books (
  id         text primary key,
  title      text,
  created_at timestamptz not null default now()
);

create table if not exists public.reviewers (
  github   text primary key,                 -- GitHub username, as in github.com/<name>
  role     text not null default 'reviewer' check (role in ('editor', 'reviewer')),
  added_at timestamptz not null default now()
);

-- one row per decision, keyed like decisions.json (the span's first word id)
create table if not exists public.decisions (
  book       text not null references public.books(id) on delete cascade,
  key        text not null,
  doc        jsonb not null,                    -- {words, old, new, status, by, rule, at, absorbed}
  deleted    boolean not null default false,    -- undone (kept, so other reviewers see the undo)
  updated_by text,                              -- GitHub username, set by the database
  updated_at timestamptz not null default now(),
  primary key (book, key)
);

-- auto decisions a reviewer undid: `lipi auto` must not re-apply them
create table if not exists public.declined (
  book text not null references public.books(id) on delete cascade,
  key  text not null,
  by   text,
  at   timestamptz not null default now(),
  primary key (book, key)
);

-- every change, for the record
create table if not exists public.events (
  id      bigint generated always as identity primary key,
  book    text not null,
  key     text not null,
  doc     jsonb,
  deleted boolean,
  by      text,
  at      timestamptz not null default now()
);
create index if not exists events_book_key on public.events (book, key);

-- the signed-in GitHub username (null for the service key used by the lipi command line)
create or replace function public.gh_user() returns text
language sql stable as $$
  select coalesce(auth.jwt() -> 'user_metadata' ->> 'user_name',
                  auth.jwt() -> 'user_metadata' ->> 'preferred_username')
$$;

create or replace function public.is_reviewer() returns boolean
language sql stable security definer set search_path = public as $$
  select exists (select 1 from public.reviewers where lower(github) = lower(public.gh_user()))
$$;

-- stamp who and when (a browser cannot claim to be someone else), and log the change
create or replace function public.stamp_decision() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if public.gh_user() is not null then
    new.updated_by := public.gh_user();
  end if;
  new.updated_at := now();
  insert into public.events (book, key, doc, deleted, by)
    values (new.book, new.key, new.doc, new.deleted, new.updated_by);
  return new;
end $$;

drop trigger if exists decisions_stamp on public.decisions;
create trigger decisions_stamp before insert or update on public.decisions
  for each row execute function public.stamp_decision();

create or replace function public.stamp_declined() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if public.gh_user() is not null then new.by := public.gh_user(); end if;
  new.at := now();
  return new;
end $$;

drop trigger if exists declined_stamp on public.declined;
create trigger declined_stamp before insert on public.declined
  for each row execute function public.stamp_declined();

-- row-level security
alter table public.books     enable row level security;
alter table public.reviewers enable row level security;
alter table public.decisions enable row level security;
alter table public.declined  enable row level security;
alter table public.events    enable row level security;

drop policy if exists "books are public" on public.books;
create policy "books are public" on public.books for select using (true);

drop policy if exists "reviewers visible to signed-in users" on public.reviewers;
create policy "reviewers visible to signed-in users" on public.reviewers for select to authenticated using (true);

drop policy if exists "decisions are public" on public.decisions;
create policy "decisions are public" on public.decisions for select using (true);
drop policy if exists "reviewers add decisions" on public.decisions;
create policy "reviewers add decisions" on public.decisions for insert to authenticated with check (public.is_reviewer());
drop policy if exists "reviewers change decisions" on public.decisions;
create policy "reviewers change decisions" on public.decisions for update to authenticated
  using (public.is_reviewer()) with check (public.is_reviewer());

drop policy if exists "declined is public" on public.declined;
create policy "declined is public" on public.declined for select using (true);
drop policy if exists "reviewers decline" on public.declined;
create policy "reviewers decline" on public.declined for insert to authenticated with check (public.is_reviewer());
drop policy if exists "reviewers re-allow" on public.declined;
create policy "reviewers re-allow" on public.declined for delete to authenticated using (public.is_reviewer());

drop policy if exists "events visible to signed-in users" on public.events;
create policy "events visible to signed-in users" on public.events for select to authenticated using (true);

-- live updates
do $$ begin
  alter publication supabase_realtime add table public.decisions;
exception when duplicate_object then null; end $$;
do $$ begin
  alter publication supabase_realtime add table public.declined;
exception when duplicate_object then null; end $$;

-- the public bucket for book files and page images (written only with the service key)
insert into storage.buckets (id, name, public) values ('books', 'books', true)
  on conflict (id) do update set public = true;

-- make the API see the new tables at once
notify pgrst, 'reload schema';
