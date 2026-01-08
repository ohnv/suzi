-- Recursively determines the total of successful nodes along a successful 
-- hierarchical pathway - i.e. if a parent node fails, it doesn't count any
-- children if if they did succeed (before the parent ultimately failed!)
-- The reason for doing this is that prior to this, when we just counted the
-- whole set, there were circumstances where e.g. 1 parent node would fail,
-- and all 100+ of its children would then be marked as 'parent_failed', which
-- completely threw off our calculation for expected estimated success %.

WITH RECURSIVE nodes_on_successful_path AS (
    -- Root nodes are always eligible
    SELECT id, state
    FROM queue_node
    WHERE parent_id IS NULL
    
    UNION ALL
    
    -- Child nodes are eligible only if parent was eligible AND succeeded
    SELECT n.id, n.state
    FROM queue_node n
        -- Grab the parent of the current node and ensure its status is 'finished'
        INNER JOIN nodes_on_successful_path parent ON n.parent_id = parent.id
    WHERE parent.state IN ('finished', 'finished_with_errors') 
      AND n.state != 'parent_failed' -- We need to disclude nodes who failed because the parent failed.
)
SELECT 
    COUNT(*) as eligible,
    COUNT(CASE WHEN state IN ('finished', 'finished_with_errors') THEN 1 END) as finished
FROM nodes_on_successful_path;