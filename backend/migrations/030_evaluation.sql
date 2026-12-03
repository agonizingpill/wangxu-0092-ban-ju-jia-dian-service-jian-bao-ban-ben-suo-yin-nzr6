-- 索引评测：查询用例、双坐席标注与定案、两快照对比运行与退步记录。
-- 标注先落库再结算；运行时按“接单”时刻的定案集合物化用例；逐例提交便于续跑。

ALTER TABLE jobs DROP CONSTRAINT jobs_status_check;
ALTER TABLE jobs ADD CONSTRAINT jobs_status_check
    CHECK (status IN ('queued', 'running', 'succeeded', 'failed'));

CREATE TABLE evaluation_cases (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    model_code text NOT NULL REFERENCES appliance_models,
    serial integer NOT NULL CHECK (serial > 0),
    query text NOT NULL CHECK (length(btrim(query)) BETWEEN 1 AND 100),
    status text NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'escalated', 'finalized')),
    correct_bulletin text REFERENCES service_bulletins,
    finalized_at timestamptz,
    decision_source text CHECK (decision_source IN ('agreement', 'adjudication')),
    decided_by text,
    decision_note text CHECK (decision_note IS NULL OR length(decision_note) <= 500),
    created_by text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK ((status = 'finalized') = (correct_bulletin IS NOT NULL AND finalized_at IS NOT NULL))
);

CREATE INDEX evaluation_cases_finalized ON evaluation_cases (finalized_at)
    WHERE status = 'finalized';

CREATE TABLE evaluation_annotations (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    case_id bigint NOT NULL REFERENCES evaluation_cases ON DELETE CASCADE,
    actor text NOT NULL,
    bulletin_code text NOT NULL REFERENCES service_bulletins,
    note text CHECK (note IS NULL OR length(note) <= 500),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (case_id, actor)
);

CREATE TABLE evaluation_runs (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    label text NOT NULL CHECK (length(btrim(label)) BETWEEN 1 AND 60),
    baseline_snapshot_id bigint NOT NULL REFERENCES index_snapshots,
    candidate_snapshot_id bigint NOT NULL REFERENCES index_snapshots,
    status text NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'running', 'completed', 'failed')),
    job_id bigint UNIQUE REFERENCES jobs,
    claimed_at timestamptz,
    cases_selected boolean NOT NULL DEFAULT false,
    created_by text NOT NULL,
    error text,
    created_at timestamptz NOT NULL DEFAULT now(),
    completed_at timestamptz,
    CHECK (baseline_snapshot_id <> candidate_snapshot_id)
);

CREATE TABLE evaluation_run_cases (
    run_id bigint NOT NULL REFERENCES evaluation_runs ON DELETE CASCADE,
    case_id bigint NOT NULL REFERENCES evaluation_cases,
    correct_bulletin text NOT NULL REFERENCES service_bulletins,
    status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'evaluated')),
    baseline_rank integer CHECK (baseline_rank >= 1),
    candidate_rank integer CHECK (candidate_rank >= 1),
    regressed boolean NOT NULL DEFAULT false,
    evaluated_at timestamptz,
    PRIMARY KEY (run_id, case_id)
);

CREATE INDEX evaluation_run_cases_pending ON evaluation_run_cases (run_id, case_id)
    WHERE status = 'pending';

CREATE TABLE evaluation_regressions (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id bigint NOT NULL,
    case_id bigint NOT NULL,
    bulletin_code text NOT NULL REFERENCES service_bulletins,
    baseline_rank integer NOT NULL CHECK (baseline_rank >= 1),
    candidate_rank integer CHECK (candidate_rank >= 1),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (run_id, case_id),
    FOREIGN KEY (run_id, case_id) REFERENCES evaluation_run_cases (run_id, case_id) ON DELETE CASCADE
);
