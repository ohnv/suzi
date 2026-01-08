-- Fails the parent and _ALL_ descendants not already in an end-state.
WITH RECURSIVE nodes_to_fail AS (
    -- Select parent node
    SELECT id, 'failure' as new_state
    FROM queue_node
    WHERE id = :parent_id
    
    UNION ALL
    
    -- Grab all descendants not in end states
    SELECT qn.id, 'parent_failed' as new_state
    FROM queue_node qn
        INNER JOIN nodes_to_fail ntf ON qn.parent_id = ntf.id
    WHERE qn.state NOT IN (SELECT state_code FROM end_states)
)

UPDATE queue_node
SET state = (
    SELECT new_state 
    FROM nodes_to_fail 
    WHERE nodes_to_fail.id = queue_node.id
)
WHERE id IN (SELECT id FROM nodes_to_fail);