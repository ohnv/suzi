SELECT qn.*,
        -- Grab unmet dependencies (if any)
       (SELECT GROUP_CONCAT(reqd.title, ', ')
        FROM queue_node_dependency dep
                JOIN queue_node reqd ON reqd.id = dep.depends_on_id 
        WHERE dep.node_id = qn.id 
          AND reqd.state NOT IN ('finished', 'skipped')
        ORDER BY reqd.title
    ) as unmet_dependencies
FROM queue_node qn
WHERE parent_id = :target_id