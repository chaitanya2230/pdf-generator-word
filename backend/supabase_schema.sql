-- SmartDoc Supabase PostgreSQL Schema & Row-Level Security
-- Run once in Supabase SQL Editor:
-- https://supabase.com/dashboard/project/kkdrevsyidnorrdlivns/sql/new

create extension if not exists pgcrypto;

-- 1. templates
create table if not exists public.templates (
    id uuid primary key default gen_random_uuid(),
    name text not null,
    document_type text not null check (document_type in ('internship', 'work_order', 'custom')),
    kind text not null default 'docx' check (kind in ('docx', 'pdf')),
    file_path text not null,
    preview_pdf_path text,
    is_harvik_master boolean not null default false,
    placeholders jsonb not null default '[]'::jsonb,
    page_count integer not null default 0,
    file_size bigint not null default 0,
    description text not null default '',
    created_at timestamptz not null default now()
);

-- 2. generation_jobs
create table if not exists public.generation_jobs (
    id uuid primary key default gen_random_uuid(),
    template_id uuid references public.templates(id) on delete set null,
    template_name text not null default '',
    document_type text not null check (document_type in ('internship', 'work_order')),
    mode text not null default 'single',
    total_documents integer not null default 0,
    successful_documents integer not null default 0,
    failed_documents integer not null default 0,
    status text not null default 'running' check (status in ('queued', 'running', 'completed', 'partial', 'failed')),
    zip_pdf_path text,
    zip_docx_path text,
    error_message text,
    created_at timestamptz not null default now(),
    completed_at timestamptz
);

-- 3. document_records
create table if not exists public.document_records (
    id uuid primary key default gen_random_uuid(),
    job_id uuid not null references public.generation_jobs(id) on delete cascade,
    document_type text not null check (document_type in ('internship', 'work_order')),
    record_hash text,
    record_data jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now()
);

-- 4. generated_documents
create table if not exists public.generated_documents (
    id uuid primary key default gen_random_uuid(),
    job_id uuid not null references public.generation_jobs(id) on delete cascade,
    record_id uuid not null references public.document_records(id) on delete cascade,
    document_type text not null check (document_type in ('internship', 'work_order')),
    display_name text not null default '',
    reference_code text not null default '',
    file_name text not null,
    file_path text not null default '',
    docx_path text,
    status text not null default 'pending' check (status in ('pending', 'completed', 'failed')),
    error_message text,
    page_count integer not null default 0,
    metadata jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now()
);

-- 5. Work Order Terms & Conditions reusable presets
create table if not exists public.wo_terms_presets (
    id uuid primary key default gen_random_uuid(),
    name text not null unique,
    terms_conditions jsonb not null default '[]'::jsonb,
    is_default boolean not null default false,
    created_at timestamptz not null default now()
);

-- 6. Backend application settings (kept server-side only)
create table if not exists public.app_settings (
    key text primary key,
    value jsonb not null,
    updated_at timestamptz not null default now()
);

-- Indexes for fast history & search
create index if not exists idx_gen_jobs_type_created on public.generation_jobs(document_type, created_at desc);
create index if not exists idx_doc_records_job on public.document_records(job_id);
create index if not exists idx_gen_docs_job on public.generated_documents(job_id);
create index if not exists idx_gen_docs_type_created on public.generated_documents(document_type, created_at desc);
create index if not exists idx_gen_docs_display_name on public.generated_documents(lower(display_name));
create unique index if not exists uq_gen_docs_job_filename on public.generated_documents(job_id, file_name);

-- Seed default Work Order Terms & Conditions preset
insert into public.wo_terms_presets (name, terms_conditions, is_default)
values (
    'Harvik Standard (Default)',
    '[
      {"kind": "numbered", "label": "Project Duration:", "text": "180 Days (extendable up to 365 days, if required)."},
      {"kind": "numbered", "label": "Payment Terms:", "text": "100% on completion of project."}
    ]'::jsonb,
    true
)
on conflict (name) do nothing;

-- Enable Row-Level Security on ALL tables
alter table public.templates enable row level security;
alter table public.generation_jobs enable row level security;
alter table public.document_records enable row level security;
alter table public.generated_documents enable row level security;
alter table public.wo_terms_presets enable row level security;
alter table public.app_settings enable row level security;

-- Grant full privileges exclusively to backend service_role and revoke from anon/authenticated
grant usage on schema public to service_role;
grant all privileges on all tables in schema public to service_role;
grant all privileges on all sequences in schema public to service_role;
revoke all privileges on all tables in schema public from anon, authenticated;

-- Deliberate strict RLS: block all direct anonymous/authenticated client access.
-- All privileged operations are routed exclusively through the FastAPI backend using SUPABASE_SECRET_KEY.
do $$
declare
    tbl text;
begin
    foreach tbl in array array[
        'templates',
        'generation_jobs',
        'document_records',
        'generated_documents',
        'wo_terms_presets',
        'app_settings'
    ]
    loop
        execute format('drop policy if exists "deny_public_%I" on public.%I;', tbl, tbl);
        execute format(
            'create policy "deny_public_%I" on public.%I for all to anon, authenticated using (false) with check (false);',
            tbl, tbl
        );
    end loop;
end $$;
