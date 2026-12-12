# Diagnostic queries — PostgreSQL

Reference used by the `postgres-dba` agent. Without access to the database, hand these queries to the user and ask for the outputs.

## Cache hit ratio

```sql
-- Cache hit ratio (target > 99% for OLTP)
SELECT sum(heap_blks_hit)::numeric / nullif(sum(heap_blks_hit) + sum(heap_blks_read), 0) AS cache_hit_ratio
FROM pg_statio_user_tables;
```

## Slowest queries

```sql
-- Top slow queries (requires the pg_stat_statements extension)
SELECT query, calls, mean_exec_time, total_exec_time
FROM pg_stat_statements
ORDER BY mean_exec_time DESC LIMIT 20;
```

## Bloat estimate per table

```sql
-- Bloat estimate (dead tuples) per table
SELECT schemaname, tablename,
  pg_size_pretty(pg_total_relation_size(schemaname||'.'||tablename)) AS total_size,
  n_dead_tup, n_live_tup,
  round(n_dead_tup::numeric / nullif(n_live_tup + n_dead_tup, 0) * 100, 2) AS dead_ratio
FROM pg_stat_user_tables
ORDER BY n_dead_tup DESC LIMIT 20;
```

## Unused indexes

```sql
-- Indexes with no scan since the last statistics reset
SELECT schemaname, tablename, indexname, idx_scan
FROM pg_stat_user_indexes
WHERE idx_scan = 0
ORDER BY pg_relation_size(indexrelid) DESC;
```

## Basic instance context

```sql
-- Version and relevant configuration
SELECT version();
SELECT name, setting, unit FROM pg_settings
WHERE name IN ('shared_buffers','effective_cache_size','work_mem','maintenance_work_mem','max_connections');
```
