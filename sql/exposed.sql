-- Closed decisions, after a given shift, that saw a memory or any of its family.
WITH RECURSIVE family(id, depth) AS (
  SELECT id, 0 FROM memory WHERE id = :memory
  UNION
  SELECT p.child, f.depth + 1 FROM memory_parent p JOIN family f ON p.parent = f.id
)
SELECT d.alert, MIN(f.depth) AS nearest, MAX(e.cited) AS cited
FROM decision d JOIN exposure e ON e.alert = d.alert JOIN family f ON f.id = e.memory
WHERE d.verdict = 'close' AND d.shift > :shift
GROUP BY d.alert ORDER BY d.alert;
