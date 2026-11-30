-- events: one row per Gmail email the poller has seen.
-- gmail_message_id is UNIQUE, so the same email can never be saved (or answered) twice.
create table events (
  id bigint generated always as identity primary key,
  gmail_message_id text not null unique,
  status text not null default 'processing'
    check (status in ('processing', 'processed', 'skipped', 'failed')),
  attempts int not null default 1,   -- how many times we tried this email
  error text,                        -- error message if it failed
  result jsonb,                      -- what the pipeline decided
  created_at timestamptz not null default now(),
  processed_at timestamptz
);

-- tickets: one row per conversation (Gmail thread).
create table tickets (
  id bigint generated always as identity primary key,
  gmail_thread_id text not null unique,
  customer_email text not null,
  subject text not null default '',
  category text,                     -- e.g. paddle-boards, shelving
  status text not null default 'open'
    check (status in ('open', 'answered', 'escalated')),
  proposed_action text,              -- next step suggested for a human, e.g. ship-panels
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- messages: every email in a conversation, incoming ('in') and our replies ('out').
create table messages (
  id bigint generated always as identity primary key,
  ticket_id bigint not null references tickets (id) on delete cascade,
  gmail_message_id text not null unique,
  direction text not null check (direction in ('in', 'out')),
  from_address text not null,
  body text not null,
  created_at timestamptz not null default now()
);

create index messages_ticket_id_idx on messages (ticket_id);

-- knowledge_base: one row per entry the AI can read (used from Step 7).
create table knowledge_base (
  id bigint generated always as identity primary key,
  section text not null,
  title text not null,
  content text not null,
  updated_at timestamptz not null default now(),
  unique (section, title)
);

-- Row level security ON with no policies = the public Supabase API cannot read
-- these tables. Our backend connects as the postgres user, which bypasses RLS.
alter table events enable row level security;
alter table tickets enable row level security;
alter table messages enable row level security;
alter table knowledge_base enable row level security;
