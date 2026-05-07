-- LangGraph PostgreSQL checkpoint tables.
-- Run this manually before switching LANGGRAPH_CHECKPOINTER=postgres.

CREATE TABLE IF NOT EXISTS public.checkpoint_migrations (
  v INTEGER PRIMARY KEY
);

COMMENT ON TABLE public.checkpoint_migrations IS 'LangGraph checkpoint schema migration versions';

CREATE TABLE IF NOT EXISTS public.checkpoints (
  thread_id TEXT NOT NULL,
  checkpoint_ns TEXT NOT NULL DEFAULT '',
  checkpoint_id TEXT NOT NULL,
  parent_checkpoint_id TEXT,
  type TEXT,
  checkpoint JSONB NOT NULL,
  metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
  PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id)
);

COMMENT ON TABLE public.checkpoints IS 'LangGraph persisted checkpoint snapshots';

CREATE TABLE IF NOT EXISTS public.checkpoint_blobs (
  thread_id TEXT NOT NULL,
  checkpoint_ns TEXT NOT NULL DEFAULT '',
  channel TEXT NOT NULL,
  version TEXT NOT NULL,
  type TEXT,
  blob BYTEA,
  PRIMARY KEY (thread_id, checkpoint_ns, channel, version)
);

COMMENT ON TABLE public.checkpoint_blobs IS 'LangGraph large checkpoint blob storage';

CREATE TABLE IF NOT EXISTS public.checkpoint_writes (
  thread_id TEXT NOT NULL,
  checkpoint_ns TEXT NOT NULL DEFAULT '',
  checkpoint_id TEXT NOT NULL,
  task_id TEXT NOT NULL,
  idx INTEGER NOT NULL,
  channel TEXT NOT NULL,
  type TEXT,
  blob BYTEA NOT NULL,
  PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id, task_id, idx)
);

COMMENT ON TABLE public.checkpoint_writes IS 'LangGraph pending channel writes';
