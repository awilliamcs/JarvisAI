# Diagnostic queries — SQL Server

Reference used by the `sqlserver-dba` agent. Without access to the database, hand these queries to the user and ask for the outputs.

## Top waits

```sql
-- Top waits (excluding benign waits)
SELECT TOP (20) wait_type, wait_time_ms / 1000.0 AS wait_s, waiting_tasks_count
FROM sys.dm_os_wait_stats
WHERE wait_type NOT LIKE 'SLEEP%' AND wait_type NOT IN ('BROKER_TASK_STOP','XE_TIMER_EVENT','LAZYWRITER_SLEEP','SQLTRACE_BUFFER_FLUSH','CHECKPOINT_QUEUE','REQUEST_FOR_DEADLOCK_SEARCH')
ORDER BY wait_time_ms DESC;
```

## Most expensive queries by CPU

```sql
-- Top queries by CPU (plan cache)
SELECT TOP (20) qs.total_worker_time / qs.execution_count AS avg_cpu_us,
       qs.execution_count, qs.total_logical_reads / qs.execution_count AS avg_reads,
       SUBSTRING(st.text, qs.statement_start_offset / 2 + 1, 200) AS statement_text
FROM sys.dm_exec_query_stats qs
CROSS APPLY sys.dm_exec_sql_text(qs.sql_handle) st
ORDER BY avg_cpu_us DESC;
```

## Current blocking

```sql
-- Sessions blocked right now
SELECT r.session_id, r.blocking_session_id, r.wait_type, r.wait_time, t.text
FROM sys.dm_exec_requests r
CROSS APPLY sys.dm_exec_sql_text(r.sql_handle) t
WHERE r.blocking_session_id <> 0;
```

## Unused indexes

```sql
-- Indexes unused since the last instance restart
SELECT OBJECT_NAME(i.object_id) AS table_name, i.name AS index_name,
       s.user_seeks, s.user_scans, s.user_lookups, s.user_updates
FROM sys.indexes i
LEFT JOIN sys.dm_db_index_usage_stats s
  ON s.object_id = i.object_id AND s.index_id = i.index_id AND s.database_id = DB_ID()
WHERE OBJECTPROPERTY(i.object_id, 'IsUserTable') = 1 AND i.index_id > 1
  AND ISNULL(s.user_seeks + s.user_scans + s.user_lookups, 0) = 0
ORDER BY s.user_updates DESC;
```

## Basic instance context

```sql
-- Version, edition and relevant configuration
SELECT @@VERSION AS version, SERVERPROPERTY('Edition') AS edition;
SELECT name, value_in_use FROM sys.configurations
WHERE name IN ('max degree of parallelism','cost threshold for parallelism','max server memory (MB)');
```
