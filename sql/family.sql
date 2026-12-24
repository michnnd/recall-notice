-- A memory and everything written because of it, however many steps away.
WITH RECURSIVE family(id, depth) AS (
  SELECT id, 0 FROM memory WHERE id = :memory
  UNION
  SELECT p.child, f.depth + 1 FROM memory_parent p JOIN family f ON p.parent = f.id
)
SELECT id, MIN(depth) AS depth FROM family GROUP BY id ORDER BY MIN(depth), id;
