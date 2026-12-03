CREATE TABLE index_snapshots (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    label text NOT NULL UNIQUE CHECK (length(btrim(label)) BETWEEN 1 AND 60),
    base_snapshot_id bigint REFERENCES index_snapshots,
    status text NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'built', 'active', 'retired')),
    build_job_id bigint UNIQUE REFERENCES jobs,
    fingerprint text CHECK (fingerprint IS NULL OR length(fingerprint) = 64)
);

CREATE UNIQUE INDEX one_active_index ON index_snapshots ((status)) WHERE status = 'active';

CREATE TABLE snapshot_documents (
    snapshot_id bigint NOT NULL REFERENCES index_snapshots,
    revision_id bigint NOT NULL REFERENCES bulletin_revisions,
    bulletin_code text NOT NULL,
    document_length integer CHECK (document_length > 0),
    PRIMARY KEY (snapshot_id, revision_id),
    UNIQUE (snapshot_id, bulletin_code),
    FOREIGN KEY (bulletin_code, revision_id) REFERENCES bulletin_revisions (bulletin_code, id)
);

CREATE TABLE index_postings (
    snapshot_id bigint NOT NULL,
    revision_id bigint NOT NULL,
    term text NOT NULL CHECK (length(term) > 0),
    term_frequency integer NOT NULL CHECK (term_frequency > 0),
    PRIMARY KEY (snapshot_id, term, revision_id),
    FOREIGN KEY (snapshot_id, revision_id) REFERENCES snapshot_documents (snapshot_id, revision_id)
);

CREATE TABLE active_index (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    snapshot_id bigint UNIQUE REFERENCES index_snapshots
);

INSERT INTO active_index (singleton) VALUES (true);
