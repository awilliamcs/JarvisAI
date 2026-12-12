# Output templates — cache and search

Reference used by the `cache-search-engineer` agent. Templates for design documents, key inventory, mapping, query DSL, relevance evaluation and postmortem. The numbers below are fictitious: replace them with the ones from the real workload.

## Cache design document

```
Service: [name]
Use case: [what is cached and why]
Workload:
  - Read QPS: peak / sustained
  - Write QPS: peak / sustained
  - Key cardinality: estimated
  - Value size: p50 / p99 / max
  - Staleness tolerance: [ms / s / min]
  - Consistency required: read-your-writes? cross-region?
Pattern: cache-aside | write-through | write-back | refresh-ahead
Key format: <service>:<entity>:<id>:<version>
TTL: base + jitter (±X%)
Invalidation: TTL | event | versioning | hybrid (declare the events)
Stampede protection: lock | early-expiration | SWR
Hot key plan: detection + mitigation
Topology: single | replica | cluster (N shards × R replicas)
Observability: hit ratio target, eviction alarm, slow log threshold
Failure mode: [behavior when the cache is down]
```

## Cache key inventory entry

```
Key:     orders:summary:{tenant}:{user_id}:v3
Format:  Hash (4 fields)
Size:    ~ 1.2 KB p95 / 8 KB max
TTL:     300s base ± 20% jitter
Source:  orders-service / GET /summary
Write:   invalidated by the "order.updated" event (tag-based)
SLI:     hit ratio ≥ 92%, p99 ≤ 2 ms
Owner:   team-orders
```

## Search index design

```
Index: products
Document target: 10M / year
Mapping:
  - id           keyword
  - title        text (analyzer: pt_brazilian_with_synonyms) + .raw keyword
  - description  text (analyzer: pt_standard)
  - sku          keyword
  - brand        keyword (eager_global_ordinals)
  - price        scaled_float (scaling 100)
  - tags         keyword
  - in_stock     boolean
  - boost_signal rank_feature
Analyzers:
  - pt_brazilian_with_synonyms: standard → lowercase → asciifolding → stop(pt) → synonym(@graph) → brazilian_stemmer
Sharding: 3 primaries × 1 replica (target of 20 GB/shard in year 2)
Refresh: 1s default; 30s during bulk ingest
ILM: hot 7d → warm 30d → cold 180d → delete 365d
Snapshot: daily to s3://search-snapshots/products/
```

## Query template

```json
{
  "query": {
    "function_score": {
      "query": {
        "bool": {
          "must":   [{ "multi_match": { "query": "<q>", "fields": ["title^3", "title.raw^5", "description"], "type": "best_fields", "tie_breaker": 0.3 } }],
          "filter": [{ "term": { "in_stock": true } }, { "terms": { "tenant": ["<t>"] } }],
          "should": [{ "match_phrase": { "title": { "query": "<q>", "boost": 2 } } }]
        }
      },
      "functions": [
        { "field_value_factor": { "field": "boost_signal", "modifier": "log1p", "missing": 0 } },
        { "exp": { "created_at": { "origin": "now", "scale": "30d", "decay": 0.5 } } }
      ],
      "score_mode": "sum",
      "boost_mode": "multiply"
    }
  }
}
```

## Relevance evaluation report

```
Baseline: 2026-MM-DD, NDCG@10 = 0.72, MRR = 0.51
Change: add a synonym graph for the 20 most common brand typos
Method: judgment list of 50 queries, relevance graded by 5 raters
Result: NDCG@10 0.72 → 0.79 (+9.7%); MRR 0.51 → 0.58 (+13.7%)
Latency impact: p99 22ms → 24ms (+9%)
Decision: ship; revisit if the catalog grows > 30%
```

## Cache postmortem entry

```
Symptom: [what the users observed]
Root cause: hot-key | stampede | mass invalidation | divergence from dual-write | eviction storm | TTL=0 leak
Mitigation applied: [what we did during the incident]
Permanent fix: [change of pattern, key format, TTL policy, topology]
Regression test: [how we will catch this next time — load test, alarm, slow log threshold]
```
