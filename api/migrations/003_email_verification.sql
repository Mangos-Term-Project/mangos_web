-- Email verification. Adds two new tables only; the users table is not
-- changed, so existing accounts keep working with no email.
--
-- users.user_id is uuid (see api/db/schema.sql, copied from Supabase).
-- Run once in the Supabase SQL editor BEFORE turning on
-- EMAIL_VERIFICATION_ENABLED in Vercel. Safe to run again.

begin;

-- The verified email for an account: the learner's own, or a parent's,
-- guardian's or teacher's. Not unique: several learners in one family or
-- class may share one address.
create table if not exists public.user_emails (
  user_id uuid primary key references public.users(user_id) on delete cascade,
  email text not null check (length(email) <= 254),
  verified_at timestamptz not null default now()
);

-- One-time codes. Only a SHA-256 digest of each code is stored.
create table if not exists public.email_verification_codes (
  code_id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.users(user_id) on delete cascade,
  email text not null check (length(email) <= 254),
  code_hash text not null,
  created_at timestamptz not null default now(),
  expires_at timestamptz not null,
  used_at timestamptz,
  attempts smallint not null default 0
);

create index if not exists email_verification_codes_user_idx
  on public.email_verification_codes (user_id, created_at desc);

-- The API connects as the table owner, so this only blocks Supabase's public API.
alter table public.user_emails enable row level security;
alter table public.email_verification_codes enable row level security;

commit;
