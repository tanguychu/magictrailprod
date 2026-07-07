-- Schéma minimal requis par ce backend.
-- À exécuter uniquement si tu utilises un projet Supabase neuf :
-- si tu réutilises le projet existant, ces tables sont déjà en place.

create table if not exists public.users (
  id uuid not null,
  email text not null,
  first_name text null,
  last_name text null,
  created_at timestamp with time zone null default now(),
  updated_at timestamp with time zone null default now(),
  utmb_index_url text null,
  constraint users_pkey primary key (id),
  constraint users_email_key unique (email)
);

create table if not exists public.integrations (
  id uuid not null default gen_random_uuid (),
  user_id uuid not null,
  provider text not null,
  external_user_id text null,
  access_token text null,
  refresh_token text null,
  expires_at timestamp with time zone null,
  connected_at timestamp with time zone null,
  refresh_token_expires_at timestamp with time zone null,
  constraint integrations_pkey primary key (id),
  constraint integrations_user_id_provider_key unique (user_id, provider),
  constraint integrations_user_id_fkey foreign key (user_id) references users (id) on delete cascade
);
