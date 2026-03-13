# graph/

## Purpose
Neo4j knowledge graph layer for **structured relationships and graph traversals**.
This is one half of the hybrid storage architecture — the other half is `db/`
(PostgreSQL + pgvector for vector similarity search).

Handles the relationship-heavy workloads:
- Judge tendency profiles (judge → decisions → outcomes)
- Argument win-rates (judge × thesis × area → success rate)
- Citation networks (decisions citing same dispositivos/precedents)
- Future Base B overlay (firm filings merged into the same graph)

## Graph Schema

### Nodes
| Label        | Key Properties                                      |
|--------------|-----------------------------------------------------|
| `Judge`      | name, normalized_name                               |
| `Chamber`    | name, area_juridica                                 |
| `Decision`   | numero_processo, tipo_decisao, data_julgamento, outcome, area_juridica, classe |
| `Edition`    | numero, arquivo_origem                              |
| `Thesis`     | numero, texto, taxonomy_label (LLM-assigned)        |
| `Dispositivo`| texto (e.g. "CF/1988, art. 22, XXI")               |
| `Precedent`  | texto (e.g. "STF, ADI 7424, Rel. Min. Gilmar Mendes") |

### Relationships
| Relationship         | From → To             | Properties          |
|----------------------|-----------------------|---------------------|
| `DECIDED`            | Judge → Decision      |                     |
| `BELONGS_TO`         | Judge → Chamber       |                     |
| `PUBLISHED_IN`       | Decision → Edition    |                     |
| `HAS_THESIS`         | Decision → Thesis     |                     |
| `CITES_LAW`          | Decision → Dispositivo|                     |
| `CITES_PRECEDENT`    | Decision → Precedent  |                     |
| `ORIGINATED_FROM`    | Decision → Comarca    | (optional node)     |

### Example Cypher Queries
```cypher
// Judge tendency: win-rate for a specific judge by area
MATCH (j:Judge {name: $judge})-[:DECIDED]->(d:Decision)
WHERE d.area_juridica = $area
RETURN d.outcome, count(*) AS total
ORDER BY total DESC

// Argument win-rate per judge
MATCH (j:Judge {name: $judge})-[:DECIDED]->(d:Decision)-[:HAS_THESIS]->(t:Thesis)
RETURN t.texto, d.outcome, count(*) AS total
ORDER BY total DESC

// Citation network: which judges cite a specific law article
MATCH (j:Judge)-[:DECIDED]->(d:Decision)-[:CITES_LAW]->(disp:Dispositivo)
WHERE disp.texto CONTAINS $article
RETURN j.name, d.outcome, count(*) AS total
```

## Consumes from
- `config.py` — Neo4j connection URI + credentials
- `extraction/` — structured `DecisaoExtraida` objects (via `ingestion/`)

## Produces to
- `analytics/` — graph traversals for judge tendencies and argument win-rates
- `retrieval/` — graph context to enrich vector search results

## Files

### `connection.py`
Neo4j driver initialization and session factory from `config.py`.
Exposes a `get_driver()` or session context manager.

### `schema.py`
Node/relationship type definitions, uniqueness constraints, and indexes.
Run once on setup (equivalent to Alembic migrations for Neo4j).

### `queries.py`
Reusable Cypher query templates used by `analytics/` and `retrieval/`.
Parameterized queries — no string formatting.

### `populate.py`
Bulk-loads extracted data into the graph. Called by `ingestion/pipeline.py`
after extraction. Idempotent — uses MERGE to avoid duplicates.

## Notes
- Neo4j runs via Docker alongside PostgreSQL (see `docker-compose.yml`)
- Python driver: `neo4j` package (async support available)
- LangChain integration: `Neo4jGraph` for schema introspection, `GraphCypherQAChain` for natural language queries
- Graph constraints ensure uniqueness on: Judge.name, Decision.numero_processo, Edition.numero
