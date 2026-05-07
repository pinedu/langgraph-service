CREATE TABLE IF NOT EXISTS public.heavy_payload_store (
  payload_key TEXT PRIMARY KEY,
  payload_type TEXT NOT NULL,
  payload_json JSONB NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

COMMENT ON TABLE public.heavy_payload_store IS 'Generic heavy payload persistence for restart-safe LangGraph large state';

COMMENT ON COLUMN public.heavy_payload_store.payload_key IS 'Opaque reference key returned to the graph state';
COMMENT ON COLUMN public.heavy_payload_store.payload_type IS 'Logical payload type, for example aggregated_text or final_answer';
COMMENT ON COLUMN public.heavy_payload_store.payload_json IS 'Serialized large payload body';
COMMENT ON COLUMN public.heavy_payload_store.created_at IS 'Creation time of the heavy payload row';
COMMENT ON COLUMN public.heavy_payload_store.updated_at IS 'Last update time of the heavy payload row';
