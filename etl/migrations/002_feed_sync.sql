-- When each outside feed last answered. Dataset timestamps can't say: every
-- ingest reloads the sample data first, which refreshes them (#129).
create table if not exists feed_sync (
  feed      text primary key,               -- host name, e.g. data.sec.gov
  synced_at timestamptz,                    -- age of the newest data it gave us
  answered  boolean not null default false  -- did it answer in the latest ingest
);
