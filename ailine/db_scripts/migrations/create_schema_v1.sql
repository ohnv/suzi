-- MIGRATION 01
-- Define all major components of initial schema
BEGIN TRANSACTION;

CREATE TABLE node_state (
    code        TEXT PRIMARY KEY,
    description TEXT NOT NULL
);

-- Node groupings define a common meaning for multiple nodes. For instance, both 'failure' and 'cancelled' 
-- state groups infer that dependencies will not be met.
CREATE TABLE node_state_group (
    id          TEXT PRIMARY KEY,
    description TEXT NOT NULL
);

-- Junction table to map node_states into node_state_groups
CREATE TABLE node_state_group_junction (
    group_id TEXT,
    state_code TEXT,

    PRIMARY KEY (group_id, state_code),
    FOREIGN KEY (group_id) REFERENCES node_state_group(id) ON DELETE CASCADE,
    FOREIGN KEY (state_code) REFERENCES node_state(code) ON DELETE CASCADE
);

-- Create all node states
INSERT INTO node_state (code, description) VALUES
    ('waiting',              'Not ready to be processed yet. Might be waiting for dependencies to be met or some other condition.'),
    ('pending',              'Ready to be processed, but is not in progress.'),
    ('in_progress',          'Currently being processed.'),
    ('interrupted',          'Stopped during process (App shutdown, power failure, etc)'),
    ('retry',                'Awaiting a retry.'),
    ('failure',              'Failed to "act"'),
    ('finished',             'Finished with no errors'),
    ('finished_with_errors', 'Finished processing, but not all children finished successfully.'),
    ('paused',               'User has paused the processing of this item and children.'),
    ('cancelled',            'User OR internal logic has cancelled the processing of this item.'),
    ('skipped',              'For non-failure reasons, the item was skipped.'),
    ('parent_failed',        'Parent failed before this node was able to be processed.'),
    ('finalize_failed',      'Failed to finalize at end of process. Marked as requiring cleanup.');

-- Create all node state groups
INSERT INTO node_state_group (id, description)
VALUES
    -- Start, end states
    ('end', 'No more processing will be required whatsoever.'),
    -- Dependency requirements.
    ('passing_dependencies', 'Passes dependency requirements.'),
    ('failing_dependencies', 'Fails dependency requirements.'),
    ('wip_dependencies', 'Neither passes nor fails dependency requirements');

-- Create re-usable node groupings
INSERT INTO node_state_group_junction (group_id, state_code)
VALUES
    -- End states
    ('end', 'finished'),
    ('end', 'finished_with_errors'),
    ('end', 'failure'),
    ('end', 'parent_failed'),
    ('end', 'cancelled'),
    ('end', 'skipped'),
    ('end', 'finalize_failed'),
    
    -- Passing deps
    ('passing_dependencies', 'finished'),
    ('passing_dependencies', 'skipped'),

    -- Failing deps
    ('failing_dependencies', 'cancelled'),
    ('failing_dependencies', 'failure'),
    ('failing_dependencies', 'finished_with_errors'),
    ('failing_dependencies', 'parent_failed'),
    ('failing_dependencies', 'finalize_failed'),

    -- WIP deps
    ('wip_dependencies', 'waiting'),
    ('wip_dependencies', 'pending'),
    ('wip_dependencies', 'in_progress'),
    ('wip_dependencies', 'interrupted'),
    ('wip_dependencies', 'retry'),
    ('wip_dependencies', 'paused');

-- Construct views from our groupings.
CREATE VIEW end_states       AS SELECT state_code FROM node_state_group_junction WHERE group_id = 'end';
CREATE VIEW pass_dep_states  AS SELECT state_code FROM node_state_group_junction WHERE group_id = 'passing_dependencies';
CREATE VIEW fail_dep_states  AS SELECT state_code FROM node_state_group_junction WHERE group_id = 'failing_dependencies';
CREATE VIEW wip_dependencies AS SELECT state_code from node_state_group_junction WHERE group_id = 'wip_dependencies';


-- queue_nodes are transformed within the python codebase into concrete classes which inherit from QueueNode. 
-- This allows for the generic handling of different types of queue_nodes (e.g. Pipeline, Step, Transform) while still
-- sharing a lot of common functionality (retry behavior, child logic, etc.)
CREATE TABLE queue_node (
    id                     INTEGER PRIMARY KEY AUTOINCREMENT,
    parent_id              INTEGER NULL,
    root_id                INTEGER NULL, -- null accommodates insertion of root node

    title                  TEXT    NOT NULL,

    -- Node-type specific values used to instantiate concrete classes
    node_type              TEXT    NOT NULL,
    data_json              TEXT    NULL,

    queue_index            INTEGER NULL,
    has_acted              INTEGER NOT NULL DEFAULT 0,
    has_gathered_children  INTEGER NOT NULL DEFAULT 0,
    state                  TEXT    NOT NULL,
    current_task           TEXT    NOT NULL DEFAULT '',

    process_time_ms        INTEGER NULL,
    start_utc_ms           INTEGER NULL,
    updated_utc_ms         INTEGER NULL,
    end_utc_ms             INTEGER NULL,

    -- Retry queue logic with error reporting
    retry_count            INTEGER NOT NULL DEFAULT 0,
    retry_at_ms            INTEGER NULL,
    error_data             TEXT    NULL,

    -- Used to track completion percentage of parent nodes.
    children_total              INTEGER NULL,
    children_deps_pass          INTEGER NOT NULL default(0), -- Children passing deps requirements
    children_deps_fail          INTEGER NOT NULL default(0), -- Children failing deps requirements
    total_child_process_time_ms INTEGER NULL,
    active_processes            INTEGER NOT NULL default(0),

    -- discrete_completion only takes into account the complete/not-complete state of this node's DIRECT children. 
    -- This means that if it has 2 children and 1 is complete and the other is 99% complete, it will be 50%. 
    discrete_completion FLOAT NULL GENERATED ALWAYS AS (
        CASE
            WHEN children_total > 0
                THEN (CAST(children_deps_pass AS FLOAT) / children_total) * 100
            ELSE
                CASE
                    WHEN state IN ('finished', 'skipped')
                        THEN 100
                    ELSE 0
                    END
            END
    ) STORED,

    -- fractional_completion takes into account the entire child tree and all branches when considering the completion 
    -- percent. Should not be set manually, but is calculated via a trigger.
    fractional_completion FLOAT NULL,

    estimated_time_remaining_ms REAL GENERATED ALWAYS AS (
        CASE
            WHEN state IN ('finished', 'finished_with_errors', 'skipped', 'failure', 'cancelled') THEN 0
            WHEN state IN ('waiting', 'interrupted', 'pending', 'paused', 'retry') THEN NULL  -- NULL = "Unknown"
            WHEN children_deps_pass = 0 OR active_processes = 0 THEN NULL
            ELSE (
                (children_total - children_deps_pass - children_deps_fail)
                * (total_child_process_time_ms / (children_deps_pass + children_deps_fail))
                / active_processes
            )
        END
    ) STORED,

    FOREIGN KEY (parent_id) REFERENCES queue_node (id) ON DELETE CASCADE,
    FOREIGN KEY (root_id) REFERENCES queue_node (id) ON DELETE CASCADE,

    -- Don't allow deletion of state code unless all nodes using it have been updated.
    FOREIGN KEY (state) REFERENCES node_state (code) ON DELETE RESTRICT
);


-- This trigger runs every time a nodes discrete_completion OR fractional_completion is updated ('discrete' being
-- GENERATED when complete/processed children changes)
-- This trigger then causes cascading triggers up the parent chain, updating the fractional_completion as it goes.
CREATE TRIGGER update_fractional_completion
AFTER UPDATE OF children_deps_pass, children_total, state ON queue_node
WHEN OLD.state != NEW.state OR
     OLD.children_deps_pass != NEW.children_deps_pass OR
     OLD.children_total != NEW.children_total
BEGIN
    UPDATE queue_node
    SET fractional_completion = (
        SELECT AVG(COALESCE(c.fractional_completion, c.discrete_completion))
        FROM queue_node c WHERE c.parent_id = NEW.parent_id
    )
    WHERE id = NEW.parent_id;
END;

-- Useful indexes
CREATE INDEX idx_queue_node_root_id ON queue_node (root_id);
CREATE INDEX idx_queue_node_parent_id ON queue_node (parent_id);
CREATE INDEX idx_queue_node_root_node_state ON queue_node (state)
    WHERE parent_id IS NULL;
CREATE INDEX idx_queue_node_children_state ON queue_node (parent_id, state);
CREATE INDEX idx_queue_node_retry_state ON queue_node (parent_id, retry_at_ms)
    WHERE state = 'retry';

-- Track dependencies between sibling queue nodes.
CREATE TABLE queue_node_dependency (
    node_id       INTEGER NOT NULL,
    depends_on_id INTEGER NOT NULL,

    FOREIGN KEY (node_id) REFERENCES queue_node (id) ON DELETE CASCADE,
    FOREIGN KEY (depends_on_id) REFERENCES queue_node (id) ON DELETE CASCADE
);

CREATE INDEX idx_queue_node_dependency_id ON queue_node_dependency (node_id);
CREATE INDEX idx_queue_node_dependency_both ON queue_node_dependency (node_id, depends_on_id);


-- Basic view to provide data for graphs, pipeline visualizations etc
CREATE VIEW queue_node_process_state AS
SELECT
    qn.id,
    qn.parent_id,
    qn.title,
    qn.state,
    -- avg_process_time_ms,
    -- ttl_process_time_ms,
    children_total,
    children_deps_pass,
    children_deps_fail,
    discrete_completion,
    CASE
        WHEN fractional_completion is NULL AND discrete_completion > 0
            THEN discrete_completion
        ELSE fractional_completion
        END
    as fractional_completion,
    estimated_time_remaining_ms,

    -- Grab ALL dependencies
    (
        SELECT JSON_GROUP_ARRAY(dep.depends_on_id)
        FROM queue_node_dependency dep
        WHERE dep.node_id = qn.id
    ) as depends_on,

    active_processes

FROM queue_node qn;

-- TODO: Determine if we want a table that sits above queue_node purely for the purpose of organization within the UI. 
-- We have that concept within the UI (i.e. 'Run') but it's more of a user-term for the root QueueNode at the moment.
-- CREATE TABLE run (
--     id           INTEGER PRIMARY KEY AUTOINCREMENT,
--     root_node_id INTEGER NOT NULL,
--     archived     INTEGER NOT NULL DEFAULT 0,
-- 
--     FOREIGN KEY (node_id) REFERENCES queue_node (id) ON DELETE CASCADE
-- );

COMMIT;
